"""Alerte Discord quand une chaîne Twitch des Saucisses passe en live (secours de Gabe, lancé par GitHub Actions).

Gabe poste en ~1 min ; ce script ne prend le relais que si un live a commencé depuis plus de 6 min sans alerte
(Gabe hors ligne, PC en veille la nuit). La liste des chaînes est dans state.json (clé « chaines ») : chacun ajoute la
sienne avec le bouton 📡 du salon 🔴・en-direct, Gabe l'écrit ici.

Variables d'environnement :
  TWITCH_CLIENT_ID, TWITCH_CLIENT_SECRET  : app Twitch (dev.twitch.tv/console)
  DISCORD_WEBHOOK_URL                     : webhook du salon 🔴・en-direct
  PING_ROLE_ID                            : rôle à pinger (🔔 Notif Live)
  TEST_MODE=1                             : poste une carte de test (sans ping) puis la supprime
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

STATE_FILE = Path(__file__).with_name("state.json")
ROLE = os.environ.get("PING_ROLE_ID", "")
WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "")
PURPLE, GREY = 0x9146FF, 0x4F545C
FALLBACK_MIN = 6  # le bot poste en ~1 min ; GitHub ne prend le relais que s'il n'a rien posté après 6 min


def http(method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": "twitch-alerts/1.0", **(headers or {})})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=20) as r:
        txt = r.read().decode()
        return json.loads(txt) if txt else None


_token = None


def twitch(path):
    global _token
    cid, secret = os.environ["TWITCH_CLIENT_ID"], os.environ["TWITCH_CLIENT_SECRET"]
    if not _token:
        q = urllib.parse.urlencode(dict(client_id=cid, client_secret=secret, grant_type="client_credentials"))
        _token = http("POST", f"https://id.twitch.tv/oauth2/token?{q}")["access_token"]
    return http("GET", f"https://api.twitch.tv/helix/{path}", headers={"Client-Id": cid, "Authorization": f"Bearer {_token}"})["data"]


def load_state():
    """Ancien format (une seule chaîne, vyke_et_neuneuff, ex-mantate_) converti au besoin."""
    try:
        s = json.loads(STATE_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        s = {}
    if "chaines" not in s:
        ancien = {k: v for k, v in s.items() if k != "heartbeat"} or {"live": False}
        s = {"chaines": {"vyke_et_neuneuff": ancien}, "heartbeat": s.get("heartbeat")}
    return s


def live_embed(login, stream, user):
    thumb = stream["thumbnail_url"].replace("{width}", "1280").replace("{height}", "720") + f"?t={int(time.time())}"
    return {
        "title": stream["title"] or "Live en cours",
        "url": f"https://www.twitch.tv/{login}",
        "color": PURPLE,
        "author": {"name": f"{user['display_name']} est en live !", "url": f"https://www.twitch.tv/{login}", "icon_url": user["profile_image_url"]},
        "fields": [{"name": "🎮 Jeu", "value": stream.get("game_name") or "Juste discuter", "inline": True},
                   {"name": "👀 Viewers", "value": str(stream.get("viewer_count", 0)), "inline": True}],
        "image": {"url": thumb},
        "thumbnail": {"url": user["profile_image_url"]},
        "footer": {"text": "Clique sur le titre pour rejoindre le live"},
        "timestamp": stream["started_at"],
    }


def delete_alert(message_id):
    try:
        http("DELETE", f"{WEBHOOK}/messages/{message_id}")
    except urllib.error.HTTPError as e:
        if e.code != 404:  # 404 = déjà supprimée (par le bot ou à la main)
            print("Impossible de supprimer l'alerte :", e.code)


def main():
    missing = [k for k in ("TWITCH_CLIENT_ID", "TWITCH_CLIENT_SECRET", "DISCORD_WEBHOOK_URL") if not os.environ.get(k)]
    if missing:
        print("Secrets manquants, rien à faire pour l'instant :", ", ".join(missing))
        return
    state = load_state()
    logins = list(state["chaines"])
    if os.environ.get("TEST_MODE") == "1":
        msg = http("POST", WEBHOOK + "?wait=true", {"embeds": [{"title": "🧪 Test des alertes Twitch", "color": PURPLE,
                   "description": "Si tu vois ce message, la connexion GitHub → Discord marche. Il va disparaître tout seul."}],
                   "allowed_mentions": {"parse": []}})
        users = twitch("users?" + "&".join(f"login={l}" for l in logins)) if logins else []
        print("Twitch OK :", ", ".join(u["display_name"] for u in users) or "aucune chaîne")
        time.sleep(15)
        http("DELETE", f"{WEBHOOK}/messages/{msg['id']}")
        print("Test OK : message posté puis supprimé")
        return

    en_live = {s["user_login"].lower(): s for s in
               (twitch("streams?" + "&".join(f"user_login={l}" for l in logins)) if logins else [])}
    for login in logins:
        c = state["chaines"][login]
        stream = en_live.get(login)
        age_min = (datetime.now(timezone.utc) - datetime.fromisoformat(stream["started_at"].replace("Z", "+00:00"))).total_seconds() / 60 if stream else 0
        if stream and stream["id"] != c.get("stream_id") and age_min < FALLBACK_MIN:
            print(f"{login} : live lancé il y a {age_min:.0f} min, on laisse le bot poster l'alerte")
        elif stream and stream["id"] != c.get("stream_id"):
            if c.get("live") and c.get("message_id"):  # ancien live jamais fermé (relance du stream)
                delete_alert(c["message_id"])
            user = twitch(f"users?login={login}")[0]
            body = {"content": f"<@&{ROLE}> 🔴 **{user['display_name']}** vient de lancer le live !" if ROLE else None,
                    "embeds": [live_embed(login, stream, user)], "username": f"🔴 {user['display_name']}",
                    "avatar_url": user["profile_image_url"], "allowed_mentions": {"roles": [ROLE] if ROLE else []}}
            msg = http("POST", WEBHOOK + "?wait=true", body)
            state["chaines"][login] = {"discord_id": c.get("discord_id"), "live": True, "stream_id": stream["id"],
                                       "message_id": msg["id"], "started_at": stream["started_at"], "title": stream["title"],
                                       "game": stream.get("game_name"), "by": "github"}
            print(f"{login} : alerte postée (secours GitHub) :", stream["title"])
        elif stream:
            c.update(title=stream["title"], game=stream.get("game_name"))
            print(f"{login} : toujours en live")
        elif c.get("live"):
            if c.get("message_id"):
                delete_alert(c["message_id"])  # live fini : l'alerte disparaît
            state["chaines"][login] = {"discord_id": c.get("discord_id"), "live": False,
                                       "last_stream_id": c.get("stream_id"), "ended_at": int(time.time())}
            print(f"{login} : live terminé")
        else:
            print(f"{login} : pas en live")

    state["heartbeat"] = datetime.now(timezone.utc).strftime("%Y-%m")  # 1 commit/mois pour garder le planning actif
    STATE_FILE.write_text(json.dumps(state, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as e:
        print("Erreur HTTP", e.code, e.read().decode()[:300], file=sys.stderr)
        sys.exit(1)
