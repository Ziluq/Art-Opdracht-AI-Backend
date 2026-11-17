# Known Pitfalls

- **2026-11-17** — `.gitignore` bevat `tests/`: nieuwe testbestanden worden niet getrackt. Gebruik `git add -f`.
- **2026-11-17** — Een `<img src>` naar `/api/...` stuurt geen Bearer-header; daarom `imageUrl()` in de frontend
  en `image_user` in de backend. Vergeet `fetch(image)` in `addWork` niet.
- **2026-11-17** — Een Bash-heredoc met een groot bestand liep stuk in Git Bash ("unexpected EOF"); schrijf grote
  bestanden met de Write-tool.
