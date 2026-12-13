# 🔴 Alertes live Twitch → Discord

Toutes les ~5 minutes, GitHub Actions vérifie si une des chaînes Twitch des Saucisses est en live (liste dans `state.json`, clé `chaines` : chacun ajoute la sienne avec le bouton 📡 du salon 🔴・en-direct, Gabe l'écrit ici).
Quand un live démarre, une alerte est postée dans le salon Discord 🔴・en-direct (avec un ping 🔔 Notif Live).
Quand il se termine, l’alerte est supprimée.

## Secrets à configurer (Settings → Secrets and variables → Actions)
- `TWITCH_CLIENT_ID` / `TWITCH_CLIENT_SECRET` : app Twitch (https://dev.twitch.tv/console)
- `DISCORD_WEBHOOK_URL` : webhook du salon

## Tester
Onglet **Actions** → « Alerte live Twitch » → **Run workflow** → cocher *test*.
