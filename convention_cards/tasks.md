# Convention card maker — tasks

Tracks pending follow-ups for `convention_cards/` (the BridgeWinners card +
reminders merge tool and its Streamlit webapp, deployed on Render at
https://ruffdraft.onrender.com).

Status key: `[ ]` not started · `[~]` in progress · `[x]` done · `[-]` dropped

## Reference

`verify_ui.mjs` drives the app end to end in a headless browser (upload, fill
reminders, generate, download) against either a local dev server or the live
deployment — run `npm install` once, then
`node verify_ui.mjs <app-url> <card-pdf-path>`.

## Backlog

- [ ] **[maybe] Rehome ruffdraft beside Trickery** {#rehome-ruffdraft} — the
      owner may move the webapp from Render into the repository's GitHub Pages
      site, at `bridge/<name>/`, as a sibling of `bridge/trickery/`.
  - Note: Pages serves static files only, so the Streamlit app would first have
    to run in the browser (Streamlit on Pyodide, as `stlite` does) or be rebuilt
    as a static page. `.github/workflows/pages.yml` says how to add a sibling.
