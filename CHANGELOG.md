# Changelog

Newest version at the top. One version per shipped change, numbered V1, V2, V3, ...

## V40 - 2026-12-11
- Nieuw: `docs/Handleiding ArtLab - Docker Desktop.pdf` (9 blz.), voor de docent: map `Ai-ArtLab\Inference`
  (`compose.nvidia.yaml`) en `Ai-ArtLab\Website` (`docker-compose.yml`) met `.env`, starten via `cmd` in de
  adresbalk, dagelijks gebruik in Docker Desktop, updaten met `docker compose pull` + `up -d`. Bron:
  `docs/handleiding/handleiding.html` + `img/` (echte screenshots). Link in `README.md`.
- Getest met een nagemaakte map op een AMD-pc (stack `compose.amd.yaml` als project `inference`): backend in
  Docker bereikt beeldserver + Ollama via `host.docker.internal`; `.env` wijzigen + `up -d` geeft `Recreated`.
- Check: `/api/servers` toont `host.docker.internal` met `imagegen: true, ollama: true`.

## V39 - 2026-12-11
- `README.md` nagelopen tegen de code en herschreven, helemaal in het Nederlands. Fouten eruit:
  `GET /api/settings/chat-catalog` bestaat niet meer (nu `GET /api/settings/chat-models/check?name=`), VS Code
  F5-config (`.vscode` bestaat niet), `tests/test_store.py` (bestaat niet), "`.gitignore` negeert `tests/`"
  (niet meer), "2FA alleen via /docs" (staat in Instellingen), "pull het chatmodel eerst" (scheduler doet het
  zelf), `analyseer_portfolio` als tool (de backend roept het vooraf zelf aan).
- Toegevoegd: alle `/auth`- en `/api/settings`-routes in tabellen per onderwerp, `.../image-models/<id>/reset`,
  taaksoort `chat_model`, `system_prompt`, tabellen `custom_models`/`platform_settings`. Dubbele stukken
  (wachtrij 2x, accounts 3x) samengevoegd. `uvicorn --reload --env-file` vervangen: werkt niet op Windows
  (zie `run.py`).
- Check: routes in README vs. `app.openapi()` vergeleken met een script (0 verschillen);
  `uvicorn app:app --port 8080 --env-file .env` → `/docs` 200, `/api/portfolio` 401, `/` 404.

## V38 - 2026-12-11
- Instellingen opnieuw ingedeeld (wens gebruiker: "ziet er slecht uit"; koos "menu links, inhoud rechts").
  `FrontEnd/src/pages/Settings.jsx`: menu `GROUPS` (Sparringpartner, Account, Geavanceerd) met eigen adres
  `#/instellingen/<onderdeel>` (`App.jsx` geeft `section` mee). Onderdelen blijven gemount (`Group` met `hidden`),
  zodat een half getypte systeemprompt niet weg is. `settings` en `useServers` zitten nu in `Settings`.
- Rijen i.p.v. losse velden: `SettingRow` (naam, waarde, knop). Taal-/beeldmodel tonen "Standaard" of de link
  "Standaard gebruiken"; knop heet "Wijzigen" (aria-label per model). `ModelsLoading` = skeleton-rijen.
- Geavanceerd = systeemprompt (breder vak, regels uit `sparring.SYSTEM` passen) + GPU-servers. Storing: `Outages`
  bij Sparringpartner, alleen voor een service die op geen enkele server draait; Vernieuwen staat per server.
- Model-pop-up: `Dialog` kreeg `footer` (vaste knoppenbalk); `.dialog.wide` heeft een vaste hoogte, lijst en
  instellingen scrollen apart. Lijst toont "In gebruik"/"Aangepast" als tekst, geen "Vast"-chip meer. LoRA-velden
  zitten in `<details className="model-advanced">` (dicht, open bij toevoegen); `onInvalidCapture` klapt hem open
  bij een fout veld. Standaard-taalmodel: velden nu disabled.
- `FrontEnd/src/styles.css`: `.settings-layout/-nav/-group`, `.setting-row`, `.dialog-footer`, `.picker-head`,
  `.model-advanced`; weg: `.settings-section`, `.settings-body`, `.account-row`, `.picker-actions`. Telefoon
  (<= 760px): menu als drie gelijke knoppen boven het paneel, pop-up in één scroll.
- `Outages` meldt ook als geen enkele server Ollama én de beeldserver samen heeft (chat werkt dan niet), ook al
  draait elk wel ergens.
- `Dialog` sluit zichzelf als zijn onderdeel verborgen wordt (context `GroupVisible`): een open `showModal()` in
  een `hidden` groep (Terug-knop of menu) maakte de hele pagina onklikbaar.
- `FrontEnd/src/services/ai.js`: `getSettings`/`listServers` geven een eigen laadfout ("Instellingen laden lukt nu
  niet.") i.p.v. de standaard "Opslaan is mislukt". `Settings.jsx`: nieuwe `LoadError` (melding + knop "Opnieuw
  laden") bij instellingen, systeemprompt en GPU-servers; `Settings` kreeg `load()` voor die knop.
- Check: `cd FrontEnd && npx vite build`; browser op 1529px en 390px (iframe), alle flows doorgelopen.

## V37 - 2026-12-11
- Vaste beeldmodellen (SD 1.5, Qwen-Image 2.1, Z-Image Turbo) zijn nu aan te passen, met "Standaard terugzetten"
  (wens gebruiker, net als de systeemprompt). `trainer.image_models()`: een `custom_models`-rij met de naam van een
  vast model vervangt diens instellingen, `changed=True`; `_image_model_out` geeft `changed` mee.
- `app/routes/ai.py`: `PUT /api/settings/image-models/<id>` mag ook voor vaste modellen (`_known_image_model`); nieuw
  `POST .../<id>/reset` (alleen vaste modellen, 404 anders). DELETE op een vast model blijft 403.
  `store.delete_custom_model` kreeg `unchoose=False`, zodat terugzetten niemands modelkeuze wist.
- `FrontEnd/src/pages/Settings.jsx` `ImageModelForm`: geen `locked` meer; vast model toont tag "Aangepast" of
  "Standaardinstellingen", tekstlink "Standaard terugzetten" met bevestiging bovenaan het formulier; geen
  "Model verwijderen" voor vaste modellen. Lijst: tag "Aangepast", tooltip van "Vast" aangepast.
  `services/ai.js`: `resetImageModel`.
- Check: `.venv/Scripts/python.exe -m unittest tests.test_model_settings` (faalt op V36, slaagt nu).

## V36 - 2026-12-11
- Taal- en beeldmodellen toevoegen en instellen in één pop-up (wens gebruiker; draait V20 "vaste lijst" terug).
  Backend: tabel `custom_models` (kind `image`|`chat`, voor iedereen) in `app/util/store.py` met
  `custom_models`, `save_custom_model`, `delete_custom_model` (zet `users.image_model/chat_model` terug op NULL) en
  `loras_on`. `app/util/trainer.py`: `image_models()` = eigen + vaste (`IMAGE_MODELS`, `train` nu een dict),
  `TRAIN_DEFAULTS`, `ARCHS` (beeld-archs van ai-toolkit beb9482); `generate_params` stuurt ook `negative_prompt`.
  `toolkit.train`/`_job_config` kregen `lr` en `rank`. `sparring._Turn.ask` voegt eigen Ollama-opties per model toe.
- Routes (`app/routes/ai.py`): `POST/PUT/DELETE /api/settings/image-models[/<id>]` (HF-check, 403 vast, 409 bij
  LoRA's), `PUT /api/settings/chat-models/<naam>/options`, `DELETE /api/settings/chat-models/<naam>` (ollama delete
  op alle nodes, 403 op `CHAT_MODEL`). `GET /api/settings` geeft nu ook `chat_options`, `default_chat_options`,
  `image_archs` en per beeldmodel `builtin` + `settings`.
- Frontend: `Settings.jsx` `ModelPicker` (native `<dialog>` via `Dialog wide`) met `ImageModelForm`,
  `ChatModelForm`, `DeleteModel` (bevestigen in de pop-up zelf); de losse sectie "Taalmodel toevoegen" is weg
  (`AddModel` staat in de pop-up, `Downloads` apart). `services/ai.js`: `addImageModel`, `saveImageModel`,
  `deleteImageModel`, `saveChatOptions`, `deleteChatModel`. CSS: `.picker`, `.model-option`, `.model-grid`,
  `.check`, `.model-current`; witte tekst op `.pill.danger` in een `.notice`.
- Check: `python -m unittest tests.test_model_settings tests.test_sparring tests.test_conversations`

## V35 - 2026-12-08
- Backend draait nu op poort 8080 i.p.v. 8000, zodat de inference-server (8000) op dezelfde machine kan
  zonder `INFERENCE_PORT` te wijzigen. Aangepast: `Dockerfile` (uvicorn `--port 8080`), `docker-compose.yml`
  (`8080:8080`), `FrontEnd/nginx.conf` (`proxy_pass http://backend:8080`), `FrontEnd/vite.config.js` (proxy),
  `run.py` (uvicorn `--port 8080`), README (URL's, `INFERENCE_PORT`-rij, "alles op één machine" zonder 8001,
  Linux-tip `extra_hosts: host-gateway`), comment bij `imagegen.PORT`.
- Na `push.bat` moet de andere machine ook de nieuwe compose hebben (poort 8080).
- Check: `docker compose up -d --build backend frontend`, dan `curl localhost:8080/docs` (200) en
  `POST localhost:5173/auth/login` (antwoord van de backend via nginx); idem via `python run.py` (vite-proxy).

## V34 - 2026-12-08
Fixes uit de repo-audit (ponytail-audit, 10 punten).
- `sparring._analyse` en `_Turn.seen` vangen ook `Image.DecompressionBombError` (geen `OSError`): een klein bestand
  met heel veel pixels liet elke chat van die student falen. Test `test_een_te_groot_beeld_laat_de_chat_niet_falen`.
- `routes/ai._gather`: elke node krijgt `NODE_SECONDS = 10` (`asyncio.wait_for`). Een node achter een firewall liet
  `GET/PUT /api/settings` (en Uitleg) tot 300 s hangen, bij opslaan 2x. Test `tests/test_gpu.py`.
- Sessietoken niet meer in logs: `Dockerfile` uvicorn `--no-access-log`, `nginx.conf` eigen
  `location /api/portfolio/images/` met `access_log off` (beeld-URL's dragen `?token=`).
- `.gitignore`: `tests/` eruit, zodat nieuwe tests in git komen. De 5 kapotte oude tests (litesqldb, pick_node) staan
  nog lokaal: verwijderen vraagt akkoord van de gebruiker.
- `tests/test_queue.py` (nieuw): `scheduler.tick` (elke vrije node een andere taak, oudste eerst, services en bezet)
  en `scheduler.recover` (chat terug in de wachtrij, training verder volgen of mislukt).
- Weg: `imagegen.status`/`pick_node`, `ollama.pick_node`, `toolkit.busy`/`pick_node` (nergens gebruikt; de scheduler
  kiest de node), ongebruikte imports, README-voorbeeld met `pick_node`, docstring over het niet-bestaande `store.add_job`.
- `Database.get_account`: `UPDATE auth_sessions ... RETURNING` verlengt de sessie bij elk gebruik tot 1 uur later;
  eerst verliep hij hard 1 uur na inloggen, ook midden in een chat. Test `test_sessie_loopt_een_uur_na_het_laatste_gebruik`.
- `store.prune_tasks`: ook `error`-taken weg na `KEEP_DONE_DAYS` (die van een verwijderd gesprek ruimde niemand op).
  Een mislukte training verdwijnt dus na een dag vanzelf uit de lijst. Test `PruneTasksTest`.
- Frontend: `data.js` (`palettes`) en `.art-shapes` weg; `Art` toont altijd het beeld (elk werk heeft er een), met de
  vaste laadkleur `#f5d9e5` die het al had.
- `toolkit.create_dataset` stuurt open bestanden (`ExitStack`) i.p.v. `read_bytes()`: piek 60 MB -> < 10 MB bij
  30 x 2 MB in de test (`tests/test_gpu.py`; `httpx.MockTransport` leest zelf alles in, daarom een eigen transport).
- Check: `.venv/Scripts/python.exe -m unittest tests.test_app tests.test_auth tests.test_mfa tests.test_sparring
  tests.test_library tests.test_conversations tests.test_default_model tests.test_gpu tests.test_queue` (52 OK).
  Logs: images gebouwd, `GET /api/portfolio/images/<x>?token=` -> token in geen enkele container-log.

## V33 - 2026-12-08
- `push.bat` (nieuw, zoals in de inference-repo): bouwt `jsimons/art-ai-backend:latest` (root) en
  `jsimons/art-ai-frontend:latest` (`FrontEnd/`) en pusht ze naar Docker Hub. `docker-compose.yml`: `image:` bij
  `backend` en `frontend` naast `build:`, zodat een andere machine met alleen compose + `.env` kan `pull`en.
  `.dockerignore`: `FrontEnd` en `*.docx` niet meer in de backend-image (kleiner, het plan niet openbaar).
  README sectie Docker: stappen voor een andere machine.
- Check: map met alleen `docker-compose.yml` + `.env`, `docker compose -p otherpc up -d` (poorten via override),
  dan `POST /auth/register` en `/auth/login` via de frontend-proxy: 201 en een token.

## V32 - 2026-12-08
- Sparringpagina vult het hele scherm onder de kop. `App.jsx`: op `#/sparring` krijgt `.app-shell` de klasse
  `fill` (flex-kolom, `height: 100dvh`), `<main>` wordt `.main-sparring` (geen max-breedte, geen padding) en de
  breadcrumb valt weg. `Sparring.jsx`: `.panel` weg van `.conversation-list` en `.chat`; de lijst is nu een
  zijbalk tegen de linkerrand (volle hoogte, rand rechts, lijst scrolt binnenin), de chat neemt de rest.
- `styles.css` `.chat`: `--chat-gutter` houdt berichten en invoer in een kolom van max 52rem in het midden,
  anders staan vraag en antwoord op een breed scherm 1000px uit elkaar.
- Telefoon (<= 760px): zoals eerst, lijst boven de chat (max 11rem), chat 78dvh, pagina scrolt.
- Check: browser 1440x765 op `#/sparring` met 25 gesprekken: pagina scrolt 0px, zijbalk x 0-256 van kop tot
  onderrand, lijst scrolt binnenin; iframe 390px: gestapeld, geen horizontale scroll; `#/portfolio` ongewijzigd.

## V31 - 2026-12-08
- Review-fixes op V30. `sparring.run`: een LoRA waarvan alle werken weg zijn krijgt `LORA_WORKS_GONE` achter de
  systeemprompt i.p.v. `EMPTY_PORTFOLIO` ("Het portfolio is nog leeg" klopte niet: de student heeft wel werk).
- Eén beeldvenster: `ImageViewer({ items, onClose })` in `FrontEnd/src/components.jsx` vervangt `Viewer` (Portfolio.jsx)
  en `Compare` (Sparring.jsx). Portfolio geeft één item `{id, image, label: title}`. Padding zit nu in `.viewer-body`,
  dus in Portfolio sluit een klik in de witte rand het venster niet meer (alleen ernaast). aria-label = de labels.
- CSS: `.compare*` en `.viewer-title` weg; `.viewer-body`, `.viewer-grid`. Breder venster en 2 kolommen op een telefoon
  via `:has(li + li)` in plaats van de JS-klasse `many`.
- Check: `.venv/Scripts/python -m unittest tests.test_sparring tests.test_conversations` en `npm run build` in `FrontEnd/`.

## V30 - 2026-12-08
- Selectie portfolio (Trello): met een LoRA ziet de sparringpartner alleen de werken waarop die LoRA getraind is.
  `_Turn.__init__` in `app/util/sparring.py` filtert `self.works` op `lora["dataset_id"]`; `_Turn.dataset()` is weg.
  Eerst gebruikte alleen de analyse vooraan de LoRA-werken: `toon_beelden` en het automatische bewijs (`evidence`)
  konden werken van buiten de LoRA tonen. Zijn alle werken van de LoRA weg, dan geen terugval op het hele portfolio
  meer: het model krijgt `EMPTY_PORTFOLIO` en geen bewijs.
- Beelden naast elkaar tonen (Trello): klik op een beeld in het gesprek opent `Compare` (`FrontEnd/src/pages/Sparring.jsx`),
  een `<dialog>` met alle beelden van dat bericht groot naast elkaar plus hun labels (met/zonder LoRA, sterktes).
  Was: elk beeld los in een nieuw tabblad. CSS `.compare`, `.compare-body`, `.compare-grid` (2 kolommen onder 760px),
  `.evidence-grid button` in `styles.css`.
- Tests: `test_met_lora_alleen_genoemde_werken_van_de_lora_als_bewijs`, `test_met_lora_geen_werk_buiten_de_lora_tonen`,
  `test_lora_waarvan_alle_werken_weg_zijn_ziet_geen_werk` (falen op V29); de bestaande bewijs-test draait nu zonder LoRA.
- Check: `.venv/Scripts/python -m unittest tests.test_sparring tests.test_conversations` en `npm run build` in `FrontEnd/`.

## V29 - 2026-12-02
- Systeemprompt aanpasbaar in Instellingen, voor het hele platform. Nieuwe tabel `platform_settings` (key/value,
  `store.system_prompt()` / `set_system_prompt()`); geen rij = `sparring.SYSTEM` uit de code. `sparring.run` gebruikt
  `store.system_prompt() or SYSTEM`; `NO_LORA` en `EMPTY_PORTFOLIO` komen er nog steeds achter.
- `GET/PUT /api/settings` (`app/routes/ai.py`): velden `system_prompt` en `default_system_prompt`. Leeg, null of gelijk
  aan de standaard = rij weg (terug naar standaard). Max 20.000 tekens. Iedereen mag hem aanpassen (geen admins,
  `shortcut:`-commentaar).
- Frontend `pages/Settings.jsx`: sectie "Systeemprompt" (`SystemPrompt`): textarea `.prompt-editor`, label
  Standaard/Aangepast, Opslaan, Wijzigingen weggooien, en "Standaard terugzetten" met bevestigingsdialoog.
  CSS `.prompt-editor`, `.prompt-actions` in `styles.css`.
- `tests/test_conversations.py`: `IMAGES` miste Z-Image Turbo (sinds commit 228d3da), daardoor faalde de test al.
- Check: `.venv/Scripts/python -m unittest tests.test_sparring tests.test_conversations`

## V28 - 2026-12-02
- Knop "Dat herken ik niet" werkte niet met Qwen3.8-27B (V27): `sparring.run` zette `REJECT_HINT` als tweede
  system-bericht achteraan, en de chat-template van Qwen3.8 weigert dat ("System message must be at the beginning").
  Nu plakt `run` de hint als `[Instructie: ...]` achter het laatste user-bericht (alleen naar het model, niet
  opgeslagen). Getest op de node, 5x elk: Qwen3.8-27B 0/5 -> 5/5, qwen3-vl:8b-instruct 5/5 -> 5/5.
- Test `test_afwijzen_zet_een_extra_instructie_vlak_voor_het_antwoord` aangepast: één system-bericht, hint in het
  user-bericht, niet opgeslagen. Faalt op de oude code.
- Check: `python -m unittest tests.test_sparring`

## V27 - 2026-12-02
- Standaard-taalmodel (`CHAT_MODEL` in `.env` en `.env.example`) is nu `hf.co/unsloth/Qwen3.8-27B-GGUF:UD-Q2_K_XL`
  (was `qwen3-vl:8b-instruct` / `qwen3-vl:4b-instruct`). Getest op de node (Ollama 0.40.16, RX 7800 XT): tools +
  vision, tool-aanroep en beeld herkennen goed, ~70 tok/s, 10,4 GB VRAM. Ollama's eigen `qwen3.8:27b` (17,7 GB) past
  niet; Bonsai ternary (`prism-ml/Ternary-Bonsai-2-27B-gguf`) laadt niet op Ollama. Code-default in `sparring.py` blijft.
- Check: `python -c "from dotenv import load_dotenv; load_dotenv(); from app.util import sparring; print(sparring.CHAT_MODEL)"`

## V26 - 2026-12-02
- Instellingen opnieuw ontworpen en naar `FrontEnd/src/pages/Settings.jsx` verhuisd (uit `App.jsx`). Eén `.panel
  .settings` (max 65rem) met `.settings-section`s: titel links (12.5rem), velden rechts, op een telefoon eronder.
  Secties: Sparringpartner (`Select` met eigen pijltje, "Opgeslagen" onder het gekozen veld in `.field-status` met vaste
  hoogte, "Standaard gebruiken"), Taalmodel toevoegen (zonder `<datalist>`; downloads met `<progress>`), GPU-servers
  (services als stip + tekst i.p.v. knop-achtige vakjes, `.notice.error` met "Vernieuwen" als een service uit staat),
  Account (nieuw).
- Account: Uitloggen (stond los bovenaan), tweestapsverificatie aan/uit in een `<dialog>` (wachtwoord → QR + code →
  8 herstelcodes) en account verwijderen (typ je gebruikersnaam). Aan- en uitzetten trekt alle sessies in
  (`Database.confirm_mfa`/`disable_mfa`), dus de dialoog eindigt met "Opnieuw inloggen".
- `request()` in `services/portfolio.js` kreeg `keepSession`: 2FA-routes geven 401 op een fout wachtwoord of foute code,
  dat logde je eerst meteen uit. Bij 401 toont hij nu de eigen foutzin i.p.v. "Ongeldige inloggegevens of verlopen sessie".
- `POST /auth/2fa/setup?format=json` geeft ook `qr` (data-URL van dezelfde PNG): elke setup maakt een nieuwe sleutel,
  dus QR en sleutel moeten uit één aanvraag komen (`app/routes/auth.py`, `MFASetup.qr`).
- Design system in `styles.css`: accent #324E83 = klikbaar (`.pill.primary` is nu blauw i.p.v. zwart, hover #263D68),
  focus 2px op 2px afstand (was 3px op 4px, zweefde los van velden), veldrand `--border-input` #8A9099 (3,2:1; was
  #AEB6C1, ~2:1), nieuwe tokens `--line-soft`, `--ok*`, `--bad*`, klassen `.control`, `.notice`, `.tag`,
  `.pill.danger-quiet`, grijze uitgeschakelde knoppen. Raakt ook Login, Portfolio en Sparring (blauwe knoppen).
- Weg: `GET /api/settings/chat-catalog` en `getChatCatalog` (de datalist was de enige gebruiker; `ollama.library()`
  blijft voor de modelcheck).
- Check: `.venv/Scripts/python.exe -m unittest tests.test_mfa tests.test_library` en `npm run build` in `FrontEnd/`.

## V25 - 2026-12-02
- Taalmodel toevoegen controleert de naam terwijl je typt. Nieuw: `ollama.lookup(name)` in
  `app/util/inference/ollama.py` leest alleen de manifest (`registry.ollama.ai/v2/...` of `hf.co/v2/...`), downloadt
  niets. Ollama: beelden/tools uit de labels op ollama.com/library/<naam> (manifest is onbetrouwbaar: qwen2.5vl heeft
  geen projector-laag). Zonder maat (`qwen3-vl`) = versies uit de catalogus met grootte; 404 = suggestie via `difflib`.
  Hugging Face: `huggingface.co/...`-URL wordt `hf.co/...`; 400 "quantization" = verkeerde versie, 400 anders = geen
  GGUF, 401/404 = bestaat niet; beelden/tools `None` (pas na downloaden bekend).
- Route `GET /api/settings/chat-models/check?name=` in `app/routes/ai.py` (502 als ollama.com/HF niet antwoordt; de
  frontend laat Toevoegen dan toch toe). `ChatModelIn` staat nu `hf.co/gebruiker/repo[:tag]` toe, geen andere host.
- `AddModel` in `FrontEnd/src/App.jsx` herschreven naar het ontwerp (8 toestanden): 400 ms debounce + AbortController,
  icoon in het veld, `model-facts`/`capability`-chips, "Kies een versie", "Bedoel je ...?", "Staat er al" met knop
  "Gebruik als taalmodel". `checkChatModel` in `services/ai.js`, CSS onder `.add-model-field` in `styles.css`.
- Check: `.venv/Scripts/python.exe -m unittest tests.test_library`

## V24 - 2026-12-02
- Nieuw vast beeldmodel Z-Image Turbo: `app/util/trainer.py` `IMAGE_MODELS["Tongyi-MAI/Z-Image-Turbo"]`, 1024x1024,
  9 stappen (= 8 echte), `guidance_scale` 0.0. Trainen met ai-toolkit-preset `arch: "zimage:turbo"` + training-adapter
  `ostris/zimage_turbo_training_adapter/..._v2.safetensors`, qfloat8, low_vram, resoluties [512, 768].
- `generate_params(model)` geeft nu ook `guidance_scale` mee als het model er een heeft: diffusers' `ZImagePipeline`
  gebruikt anders 5.0, fout voor een gedistilleerd model. SD 1.5 en Qwen krijgen niets extra's.
- Waarom niet FLUX.3 Klein (gevraagd): de ComfyUI-repo heeft geen `model_index.json`, de originele laadt alleen met
  `ModularPipeline` uit diffusers git main (beeldserver staat op 0.42.1), is gated en vraagt ~31 GB.
- README: modellenlijst en `IMAGE_MODEL`-rij.
- Check: `.venv/Scripts/python.exe -m unittest tests.test_sparring` (nieuwe test faalt op de oude code).
  Live beeld en training op de GPU-node: nog niet gedaan, node was offline.

## V23 - 2026-12-01
- Elke observatie krijgt bewijs (Trello "Observaties onderbouwen met eigen werk"): `app/util/sparring.py`
  `_Turn.evidence(answer)`. Heeft een antwoord geen beelden (niet bij "Dat herken ik niet", leeg portfolio of
  `TOOL_FAILED`), dan zet `run` er een `toon_beelden`-aanroep vóór, zoals het model zelf zou doen: de werken
  waarvan de titel in het antwoord staat, anders de werken van de LoRA (`_Turn.dataset()`, nu ook gebruikt door
  `portfolio()`) als er in het gesprek nog geen werk getoond is. Live gemeten (qwen3-vl:8b-instruct, LoRA "Van Gogh",
  "Wat komt er steeds terug in mijn werk?"): voorheen 5/9 met beelden, nu 9/9.
- `SYSTEM`: spreek de student aan met "je", nooit "u". Live: voorheen 3/14 antwoorden met "u"/"uw", nu 0/14.
- Check: `.venv/Scripts/python.exe -m unittest tests.test_sparring` (3 nieuwe tests, falen op de oude code) en het
  live script (7 chats + privacy + verwijderen) tegen de GPU-node.

## V22 - 2026-12-01
- Informatiepagina (Trello "Informatie pagina"): `FrontEnd/src/pages/Uitleg.jsx`, route `#/uitleg`, menu-item
  "Hoe het werkt" in `navigation` (`App.jsx`). Vier panelen: de modellen (taal- en beeldmodel van de student uit
  `GET /api/settings`, met link naar Instellingen), waarop ze getraind zijn, hoe een observatie ontstaat (analyse per
  werk -> patronen -> bewijs -> open vraag -> "Dat herken ik niet"), en privacy van gesprekken. CSS `.info-*` in
  `styles.css`; `.info-models` wordt één kolom onder 760px.
- Check: `npm run build` in `FrontEnd/`; in Chrome op `http://[::1]:5173/#/uitleg` met een testaccount: echte
  modelnamen, beeldmodel wisselen in Instellingen verandert de pagina, op 360px geen horizontale scroll.

## V21 - 2026-12-01
- Sparringpartner ziet zijn eigen beelden: `app/util/sparring.py` `_Turn.seen(result)` zet de beelden van
  `genereer_beelden`/`toon_beelden` als `images` (JPEG 512px, base64) op het tool-bericht, alleen in de lopende beurt
  (niet opgeslagen). Gemeten met een beeld dat niet bij de prompt past: zonder beschreef het model 9/10 keer zijn
  eigen prompt, met 9/10 keer het beeld. Tool-tekst en regel in `SYSTEM`: het zijn jouw beelden, niet het werk van
  de student. Aanleiding: gesprek e19e7c32 vroeg naar "tijdsverlies" bij een klok die niet in het beeld stond.
- Portfolio altijd bekend: `_Turn.portfolio()` zet de analyse vooraan in het gesprek als al gedane tool-aanroep
  (`PORTFOLIO_ASK` -> tool_call `analyseer_portfolio` -> tool-resultaat -> `PORTFOLIO_DONE`), niet opgeslagen. De
  tool `analyseer_portfolio` is weg uit `TOOLS` (staat nog in `TOOL_AS_TEXT`). Nieuwe regel: bij een vraag om een
  beeld, richting of nieuw stuk eerst `genereer_beelden`; werkvorm "Verder bouwen op eerder werk".
  Gemeten (qwen3-vl:4b-instruct, 2 vragen, 10x eerste stap): oude tool 3/10 een beeld en nooit analyse + beeld;
  portfolio in de systeemprompt 0/10; als al gedane analyse 7/10. Hele lus: 8/10 + 4/6 met echte beelden, met
  echte werktitels (voorheen verzonnen, bv. "Stille Nacht, Gele Vlag").
- Check: `.venv/Scripts/python.exe -m unittest tests.test_sparring` (nep-analyse vooraan, beelden naar het model).

## V20 - 2026-12-01
- Beeldmodellen zijn een vaste lijst: `app/util/trainer.py` `IMAGE_MODELS` (SD 1.5: 512x512, 20 stappen; Qwen-Image
  2.1: 1024x1024, 30 stappen) met per model `label`, `size`, `steps` en `train` (ai-toolkit-tuple, was `TRAIN`).
  `generate_params(model)` vervangt `GENERATE`; `chosen_model(user_id)` = keuze uit Instellingen of `BASE_MODEL` als
  die niet in de lijst staat. `IMAGE_MODEL` moet in de lijst staan (anders `RuntimeError` bij start);
  `IMAGE_SIZE`/`IMAGE_STEPS` vervallen. Reden: een LoRA trainen vraagt per model eigen instellingen.
- "Beeldmodel toevoegen" weg: `models.add_image_model`/`IMAGE_ERRORS`, taaksoort `image_model` in `scheduler`,
  `POST /api/settings/image-models`. `GET /api/settings` geeft `image_models: [{id, label}]`, geen
  `trainable_image_models` meer; `PUT` met een beeldmodel buiten de lijst = 422. `POST /api/trainings` geen 503 meer.
- Zoeken bij taalmodel toevoegen: `ollama.library()` leest ollama.com/search?c=vision&c=tools&page=N (header
  `HX-Request: true`, anders stuurt de site terug naar pagina 1), slaat `cloud`-modellen over, geeft `naam:maat`,
  een dag gecachet in het geheugen. Route `GET /api/settings/chat-catalog`. Frontend `AddModel` krijgt
  `suggestions` als native `<datalist>` (zonder al gedownloade modellen).
- GPU-servers: `GET /api/servers` (status uit `store.services()`, lopende taak, modellen via `ollama.models` en
  `imagegen.models` alleen als die service aan stond, max. 10 s). Frontend `Servers` + `ModelList` in `App.jsx`,
  CSS `.server*`. `.add-model` + label kregen `grid-template-columns: minmax(0, 1fr)`: op 360px stak de knop 5px uit.
- Check: `.venv/Scripts/python.exe -m unittest tests.test_conversations tests.test_sparring tests.test_library tests.test_default_model`
  en in Chrome op `#/instellingen`: 45 modellen in de dropdown, Qwen-Image kiezen = "Opgeslagen", serverpaneel
  toont de echte node.

## V19 - 2026-12-01
- LoRA-training op SD 1.5 crashte vóór stap 1 met "text input must be of type `str`". ai-toolkit maakt eerst een
  baseline-sample en gebruikt dan `sample.neg` als negatieve prompt; de standaard daarvan is `False`, wat de
  CLIP-tokenizer weigert. `_job_config` in `app/util/inference/toolkit.py` geeft nu `"neg": ""` mee.
- Check: testjob (20 stappen, dataset van taak 22) via `toolkit.train` op de GPU-node: status `completed`,
  baseline-sample zonder fout, `fixtest-neg.safetensors` gemaakt; daarna opgeruimd.

## V18 - 2026-12-01
- Standaardtaalmodel (`CHAT_MODEL`) komt vanzelf op een GPU-node: `app/util/scheduler.py` `prepare(old, new)`
  ziet na elke servicecheck welke nodes Ollama net bereikbaar hebben (eerste verbinding of weer terug) en start
  `_ensure_chat_model(host)`: `ollama.models` checken, ontbreekt het dan `ollama.pull`. Zolang staat de host in
  `_preparing` en slaat `tick()` hem over, zodat chats wachten in plaats van te falen met "Het taalmodel staat nog
  niet op de GPU-server". Fout bij downloaden: alleen in de log. Aanleiding: nieuwe GPU-pc met lege Ollama.
- Check: `python -m unittest tests.test_default_model`

## V17 - 2026-11-30
- Modellen toevoegen in Instellingen, voor iedereen. `POST /api/settings/chat-models` (Ollama-naam) en
  `POST /api/settings/image-models` (Hugging Face `eigenaar/naam`) zetten een taak `chat_model`/`image_model` in
  de wachtrij (`app/util/scheduler.py` `SERVICE`/`RUN`). 409 als het model er al is of al wordt toegevoegd.
- `app/util/models.py`: `add_chat_model` = `ollama.pull` met voortgang; kan het model geen `tools` + `vision`,
  dan `ollama.delete` (alleen als het er nog niet stond) en een melding. `add_image_model` = Ollama van de GPU
  en één testbeeld (256x256, 1 stap), zodat de beeldserver downloadt en controleert; fouten zoals
  `model_not_found`/`model_unsupported` worden een Nederlandse melding (`IMAGE_ERRORS`).
- `app/util/inference/ollama.py`: `suitable`, `pull` (stream, NDJSON), `delete`.
- Beeldmodel kiezen per student: kolom `users.image_model` (`store.image_model`/`set_image_model`).
  `GET /api/settings` geeft `image_model`, `default_image_model`, `image_models` (IMAGE_MODEL + `/v1/models`
  van de nodes) en `trainable_image_models`. `PUT` verandert alleen de velden die meekomen.
  `sparring.py` maakt beelden zonder LoRA met het gekozen model; `POST /api/trainings` legt het gekozen model
  vast in de payload (`base_model`), `trainer._start` traint daarop (oude taken: `BASE_MODEL`).
- Frontend `App.jsx`: `Models` + `AddModel` (veld + Toevoegen, voortgang met `TaskProgress`, fout met
  Sluiten = `cancelTask`). Beeldmodel-select is nu te kiezen, met "geen LoRA trainen" bij modellen buiten
  `trainer.TRAIN`. `taskState` toont een percentage voor elke taak met voortgang. CSS `.add-model*`.
- Check: `python -m pytest tests/test_models.py tests/test_conversations.py tests/test_trainer.py tests/test_sparring.py -q`
  en in Chrome op `#/instellingen`: `smollm:135m` toevoegen = melding + weer van de node, `segmind/tiny-sd` =
  "geen diffusers-model", `nota-ai/bk-sdm-tiny` = klaar en te kiezen; daarna "Maak een afbeelding van een kat"
  geeft `meta.basismodel` = dat model. Ollama-namen zonder host (max. één `/`).

## V16 - 2026-11-30
- Eén beeldmodel voor trainen en genereren: `IMAGE_MODEL` is nu ook het trainmodel (`app/util/trainer.py`).
  `TRAIN_MODEL`/`TOOLKIT_MODEL`/`SCHEDULER`/`RESOLUTION`/`GUIDANCE` vervangen door `TRAIN[model]` met de
  ai-toolkit-instellingen voor Qwen-Image-2.1 (`qwen_image_2`, flowmatch) en SD 1.5 (`arch: sd1`, ddpm, 512, 7.0).
  Onbekend model: `POST /api/trainings` geeft 503, een wachtende taak faalt met `TaskFailed`.
- Instellingen (`FrontEnd/src/App.jsx`): label "Beeldmodel" in plaats van "Beeldmodel voor beelden zonder LoRA".
- Check: `python -m unittest tests.test_trainer` (echte training op NVIDIA nog niet gedraaid).

## V15 - 2026-11-30
- Zoeken, Verwijderen en Werk toevoegen op één regel (`styles.css`): `.portfolio-tools` was maximaal
  28rem breed, nu `flex: 0 1 44rem` met `.pill { white-space: nowrap }`. Tot 1000px krijgt de balk een
  eigen regel onder de titel; onder 430px heeft het zoekveld een eigen regel (te smal voor drie).
- Check: in Chrome `#/portfolio` op 1440/1100/760: drie onderdelen op dezelfde hoogte.

## V14 - 2026-11-30
- Portfolio-knoppen vereenvoudigd (`FrontEnd/src/pages/Portfolio.jsx`): "Alles"/"Nieuwste" en
  "Alles selecteren" weg (lijst staat al nieuwste eerst uit `App`). Zoeken alleen op titel, zoals het
  veld zegt (was ook medium en tags). "Selecteer" heet nu "Verwijderen"; daarna kies je werken, de
  knop heet `deleteLabel()` ("Verwijder dit werk" / "Verwijder deze N werken") met "Annuleer" ernaast.
- Bevestigen gebeurt in een pop-up `ConfirmDelete` (native `<dialog>`, `.confirm` in `styles.css`):
  Esc, klikken naast het venster of "Werken houden" (heeft de focus) = niets weg. `DeleteSelected` en
  `.selection-confirm` zijn verwijderd.
- Check: `cd FrontEnd && npm run build`, dan in Chrome op `#/portfolio` verwijderen + annuleren.

## V13 - 2026-11-30
- Fix voor V12: geen beeld bij "Maak een afbeelding van een kat" (leeg portfolio). Het model schreef
  "Genereer_beelden met prompt: ..." als tekst. Oorzaak: de `EMPTY_HINT` als laatste system-bericht.
  Gemeten met een los script tegen het echte qwen3-vl:4b-instruct (10x per variant): hint achteraan
  0/10 tool-aanroepen, geen hint 10/10 maar verzint dan observaties, feit in de systeemprompt 10/10 en
  eerlijk. `app/util/sparring.py`: `EMPTY_HINT` is nu `EMPTY_PORTFOLIO`, achter `SYSTEM` geplakt
  zoals `NO_LORA`.
- Toolnaam in de tekst voor de student (`TOOL_AS_TEXT`) wordt `TOOL_FAILED` ("Dat lukte me nu niet").
  Geen tweede poging (een hint achteraan gaf 0/10). Beloftes herkennen ("ik maak een beeld") gaf valse
  alarmen en is weggelaten.
- `genereer_beelden` zonder LoRA: een sterkte boven 0 wordt 0 in plaats van een `ToolError`; met die
  fout gaf het model het op.
- Tests in `tests/test_sparring.py` aangepast; check: `python -m pytest tests/test_sparring.py -q`.

## V12 - 2026-11-30
- Sparringpartner verzon observaties bij een leeg portfolio (op "Hoi": "je werkt vaak met donkere
  kleuren"). `app/util/sparring.py`: nieuwe `EMPTY_HINT`, door `run()` als laatste system-bericht
  toegevoegd als `turn.works` leeg is (zelfde truc als `REJECT_HINT`; de regel in `SYSTEM` alleen
  werd genegeerd). Eerste versie ("zeg dat je niets hebt gezien") blokkeerde ook beelden maken; de
  hint zegt nu eerst dat `genereer_beelden` wel mag (sterkte 0) en alleen bij "wat zie je in mijn
  werk?" eerlijk te zeggen dat er nog niets is.
- `tests/test_sparring.py`: `Fake(works=...)` + test dat de hint er alleen bij een leeg portfolio is.
- Check: `python -m pytest tests/test_sparring.py -q`; echt getest met qwen3-vl:4b-instruct.

## V11 - 2026-11-30
- Instellingen tonen nu ook het beeldmodel. `GET /api/settings` (`app/routes/ai.py`) geeft
  `image_model` = `trainer.BASE_MODEL` (uit `IMAGE_MODEL`, nu `stable-diffusion-v1-5/...`).
  `App.jsx` `ChatModel`: uitgeschakelde select "Beeldmodel voor beelden zonder LoRA" met één optie;
  tooltip zegt dat een LoRA het model gebruikt waarop hij getraind is. Kiezen kan nog niet
  (shortcut-commentaar op beide plekken); later een lijst zoals `chat_models`.
- `tests/test_conversations.py` verwacht `image_model` in de instellingen.
- Check: `python -m pytest tests/test_conversations.py -q`

## V10 - 2026-11-30
- Leeg portfolio legt het gewicht op uploaden (`Portfolio.jsx`, `const empty`): groot uploadvak
  `.first-upload` (icoon, "Voeg je eerste werk toe", primaire knop, `fileRules`), de zoek-, volgorde-
  en selecteerknoppen en "0 kunstwerken" verborgen. De file-input staat nu buiten de knoppenbalk,
  zodat hij altijd bestaat.
- `Loras.jsx`: zonder werk geen trainformulier; de hele LoRA-sectie verdwijnt als er ook geen LoRA's
  of lopende trainingen zijn. Oude LoRA's blijven zichtbaar als je al je werk verwijdert.
- Check: `cd FrontEnd && npm run build`, dan `#/portfolio` met een leeg account in Chrome.

## V9 - 2026-11-30
- Sparringpartner voelt nu als een chat (`FrontEnd/src/pages/Sparring.jsx`): twee kolommen
  (gesprekken + chat), avatar ✳, eigen bubbels rechts in accentkleur, bubbels van dezelfde
  afzender gegroepeerd (`Row`, `.chat-row.cont`), typ-indicator met puntjes (`.typing .dots`), je
  vraag verschijnt meteen (`pending`). De chat is `min(80dvh, 860px)` hoog en scrolt binnenin.
- Het eerste bericht kiest de sparringpartner, alleen in de browser (gaat nooit naar de server):
  geen werk en geen LoRA = "Werk uploaden"; wel werk, geen LoRA = "Train een LoRA"; met LoRA's =
  kaarten per LoRA met thumbnails van de trainingswerken + "Zonder LoRA" (`Partner`). Daarna de
  starters. `Sparring` krijgt `loading` van `App.jsx`, zodat niemand met werk heel even "upload
  eerst" ziet. In een bestaand gesprek staat bovenaan met welke LoRA je praat + de werken.
- Het `Mirror`-paneel is weg. De uitleg staat nu als vaste melding bovenaan de chat
  (`.chat-notice`): eigen GPU-server, niets naar OpenAI/Google of een ander techbedrijf.
- Nieuwe `Disclosure` in `components.jsx` + `.disclosure` in `styles.css` voor alle uitklap-uitleg
  ("Wat is een LoRA?", "Bekeek n werken", "Hoe kwam dit tot stand?"): i-icoon, draaiend pijltje,
  lichtblauw vak. `.evidence`: beelden max 14rem, 3 naast elkaar ook op 360px
  (`flex: 1 1 3.5rem`), bubbel krimpt mee (`contain: inline-size` op de uitleg).
- `Thumbs` toont "+N" als er meer werken zijn dan vakjes (`.thumbs-more`). Zijn de trainingswerken
  uit het portfolio verwijderd, dan zegt het gesprek dat in plaats van een lege lijst. Gesprekstitel
  in de chatkop maximaal 2 regels.
- Check: `cd FrontEnd && npm run build`, dan `python run.py` en `#/sparring` in Chrome.

## V8 - 2026-11-30
- Nieuwe startpagina `#/home` (`FrontEnd/src/pages/Home.jsx`): de blauwe hero (verhuisd uit
  `Portfolio.jsx`) en drie kaarten (`.home-grid`, `.home-card`) met wat je hebt plus één knop:
  Portfolio (aantal werken + 4 nieuwste thumbnails), LoRA's (aantal, trainingen bezig, 3 namen),
  Sparringpartner (aantal gesprekken, laatste gesprek → "Verder praten"). Portfolio was eerst ook
  de home, dat voelde dubbel.
- `App.jsx`: menu-item Home, standaardroute `/home`, logo en 404-knop naar `#/home`,
  `main-portfolio` heet nu `main-home`, breadcrumb overal behalve op home. Route
  `#/portfolio/loras` scrolt naar de LoRA-sectie (`#loras`); de trainingsbalk (`components.jsx`)
  en de "Train er een"-link in `Sparring.jsx` gaan daarheen.
- `Portfolio.jsx`: titel is nu `<h1>`, "Werk toevoegen" staat als enige `.pill.primary` in de
  kop (tooltip met slepen + `fileRules`). "Start training" in `Loras.jsx` is daarom een gewone
  `.pill` (één primaire knop per scherm). `.portfolio-list` krijgt geen eigen padding meer
  (zit in `.main-content`), sleeprand `outline-offset` 8px.
- Check: `cd FrontEnd && npm run build`, dan `python run.py` en `#/home` in Chrome.

## V7 - 2026-11-30
- Frontend nagelopen met de ui-patterns-regels. `FrontEnd/src/styles.css`: radiusschaal
  (`--radius-sm` 4, `--radius` 8, `--radius-lg` 12 voor `.panel`, `.work-card`, `.viewer`); alle knoppen,
  velden, `.training-pill`, gesprekslinks en `summary.text-link` minstens 44px hoog; hover-stijlen in
  `@media (hover: hover)`; `text-wrap: balance` op h1-h3; `tabular-nums` op tellers en datums; effen
  hero zonder verloop; `.error` en mislukte uploads met rand in plaats van rode streep links; `.warn`
  (te weinig werken gekozen) niet meer rood; `.overview-card` (Instellingen) krijgt padding.
- `App.jsx`: avatar toont de eerste letter van de gebruikersnaam (was vast "S"); Instellingen zonder
  ondertitel en zonder de Demomodus-kaart (beloofde "alles verwijderen", maar daar is geen knop voor).
- `Portfolio.jsx`: lege portfolio krijgt een knop "Werk toevoegen" plus toegestane types en 12 MB
  (`fileRules`); dezelfde regel staat in de sleep-melding en de tooltip van de hero-knop.
- `Loras.jsx`: geen ✦ meer, "Spar hierover" is een gewone knop (één primaire knop per scherm),
  uitleg over LoRA's achter "Wat is een LoRA?", trainingsduur als tooltip op "Start training".
- `Sparring.jsx`: invoer is een `<textarea>` die tot 5 regels groeit (`field-sizing`), Enter verstuurt
  en Shift+Enter maakt een nieuwe regel; de chat scrollt alleen mee als je al onderaan stond
  (`following`-ref); starters die een LoRA nodig hebben worden verborgen in plaats van uitgeschakeld
  met een tooltip; "Nieuw gesprek" is een gewone knop; ✦ weg. `PageHeading` ondertitel optioneel.
- Check: `cd FrontEnd && npm run build`, daarna `python run.py` en in Chrome getest (zie sessie).

## V6 - 2026-11-30
- Afspraak over modellen vastgelegd, geen gedragswijziging. `app/util/trainer.py`: `shortcut:`-commentaar dat
  trainen op `IMAGE_MODEL` moet gaan gebeuren (nu nog vast `TRAIN_MODEL` = Qwen-Image, omzetten zodra trainen op
  een NVIDIA-node te testen is) en dat maat/stappen later per model door admins worden ingesteld.
  `memory/decisions.md`: dezelfde afspraak. Lokale `.env`: uitleg dat `IMAGE_SIZE`/`IMAGE_STEPS` bij het model horen.
- Check: `python -m unittest tests.test_sparring`.

## V5 - 2026-11-30
- Taalmodel kiezen per student (Trello "Taalmodel kiezen voor sparringpartner"). `app/util/store.py`: kolom
  `users.chat_model` (NULL = standaard), `chat_model()` en `set_chat_model()`. `app/util/inference/ollama.py`
  `chat_models(node)`: alleen modellen met `tools` én `vision` in `/api/show` (de sparringpartner heeft beide nodig).
  `app/routes/ai.py`: `GET /api/settings` (`chat_model`, `default_chat_model`, `chat_models`) en `PUT /api/settings`
  (422 voor een model dat niet in die lijst staat; leeg = standaard). Shortcut: later kiezen admins welke modellen
  mogen.
- `app/util/sparring.py` `_Turn`: gebruikt `self.model` (keuze van de student of `CHAT_MODEL`); geeft Ollama 404 op
  het gekozen model, dan nog een keer met `CHAT_MODEL`. Met een LoRA blijft het beeld op `lora["base_model"]`
  (bestond al, nu met test).
- `FrontEnd/src/App.jsx` `ChatModel` in Instellingen: keuzelijst "Taalmodel van je sparringpartner", bewaart bij
  wijzigen, en een foutmelding als het gekozen model niet meer op de GPU-server staat. `services/ai.js`:
  `getSettings`, `saveSettings`.
- Kleine GPU's: `app/util/trainer.py` `BASE_MODEL` (beelden zonder LoRA) uit `IMAGE_MODEL`, `GENERATE` uit
  `IMAGE_SIZE`/`IMAGE_STEPS`; trainen blijft op `TRAIN_MODEL` (Qwen-Image). `imagegen.PORT` uit `INFERENCE_PORT`
  (backend en GPU-stack op één machine: 8000 is dan al bezet). README en `.env.example` bijgewerkt.
- Tests: `tests/test_sparring.py` opnieuw geschreven (was nooit gecommit): basismodel van de LoRA, zelfde seed en
  prompt, sterkte-grenzen, zonder LoRA, modelkeuze + terugval, afwijzen, dubbele tool, alleen eigen werken.
  Nieuw `tests/test_conversations.py` (echte Postgres): gesprekken privé en verwijderbaar, modelkeuze per account.
- Check: `python -m unittest tests.test_sparring tests.test_conversations tests.test_store tests.test_auth
  tests.test_mfa tests.test_app` en `docker compose up -d --build`; alle werkvormen getest in de browser.

## V4 - 2026-11-25
- Massaal uploaden, titel optioneel. `app/routes/portfolio.py` `add_work`: `title` is optioneel; leeg wordt de
  bestandsnaam zonder extensie (`FilePath(image.filename).stem`), anders "Naamloos werk". De titel blijft nodig
  voor de training-captions en voor de sparringpartner ("je werk X").
- Detailpagina weg: `FrontEnd/src/pages/WorkDetail.jsx` en route `#/werk/<id>` verwijderd, net als
  `#/sparring/werk/<id>` (`presetWorkId` in `Sparring.jsx`). Werken in de chat openen nu als afbeelding.
- `pages/Portfolio.jsx`: "Werk toevoegen" opent een `<input type="file" multiple>`; slepen op het portfolio
  werkt ook (`.dropping`, `.drop-hint`). Uploads gaan na elkaar met een eigen status per bestand
  (`UploadStatus`): "x van n", mislukte bestanden met reden en "Opnieuw" (niet bij verkeerd type of >12 MB).
  `AddWorkDialog` weg.
- Selecteer-modus (`DeleteSelected`): werken aanvinken, "Alles selecteren", "Verwijder N werken" met
  bevestiging ("Werken houden" krijgt focus). Verwijdert per werk via `DELETE /api/portfolio/<id>`.
- Klik op een werk opent `Viewer` (native `<dialog>`, Esc sluit). `WorkCard` (`components.jsx`) is nu een
  `<button>` met `aria-pressed` in de selecteer-modus; `Art` is versimpeld (geen detail-variant).
- `services/portfolio.js`: `uploadWork(file)` (type en grootte vooraf gecheckt) vervangt `addWork` en
  `readLocalImage`. Dode CSS van de detailpagina en het oude uploadvenster weg.
- Check: `cd FrontEnd && npm run build`; handmatig getest: 6 bestanden tegelijk (1 fout), slepen, venster,
  2 werken selecteren en verwijderen.

## V3 - 2026-11-25
- Na de eerste echte test: `app/util/sparring.py` `_Turn.call` weigert een tool-aanroep die deze beurt al
  gedaan is (`self.done`), want qwen3-vl riep `toon_beelden` 3x hetzelfde aan. `SYSTEM`: werken bij titel
  noemen, nooit id's of toolnamen; elke tool hoogstens één keer per vraag.
- `FrontEnd/src/pages/Sparring.jsx`: tekst van een assistent-bericht mét `tool_calls` wordt niet getoond
  (dat is hardop denken; het antwoord komt erna, anders stond het er dubbel). Lege gesprekkenlijst heeft tekst.
- `_Turn.ask`: bij een 5xx van Ollama na 10 s (`RETRY_SECONDS`) één keer opnieuw en de foutmelding loggen.
  Gezien vlak na een training: Ollama gaf 500 bij het laden van het model.
- Nieuw `POST /api/conversations/<id>/retry` (`app/routes/ai.py`): opnieuw antwoorden op de laatste vraag
  zonder hem dubbel op te slaan (409 als er geen open vraag is of er al een antwoord loopt).
- `Sparring.jsx`: laatste vraag zonder antwoord en niets in de wachtrij → foutmelding + "Probeer opnieuw"
  (ook als het mislukte terwijl de pagina dicht was). Bug weg: bij wisselen van gesprek riep de pagina
  `cancelTask` aan op de taak van het vorige gesprek (kon een wachtende vraag annuleren). Klare taken worden
  alleen nog opgeruimd als ze van dit gesprek en `done` zijn.
- `scheduler._message`: een HTTP-fout van de GPU-server heet nu "gaf een fout", niet "niet bereikbaar".
- SP-04: na "Dat herken ik niet" verdedigde qwen3-vl zijn observatie. `sparring.run` zet bij een bericht dat
  begint met `REJECT` een extra system-bericht (`REJECT_HINT`) vlak voor het antwoord (niet opgeslagen).
  Getest: het model erkent het nu en vraagt door. `SYSTEM` zegt hetzelfde voor vrije tekst.
- Check: `python -m tests.test_sparring` (dekt de dubbele aanroep) en `cd FrontEnd && npm run build`.

## V2 - 2026-11-25
- Plan van Aanpak v2: ArtLab wordt een sparringpartner. Nieuw `app/util/sparring.py`: `run(task, node)`
  beantwoordt een `chat`-taak met Ollama `CHAT_MODEL` (env, standaard `qwen3-vl:8b`) en drie tools:
  `analyseer_portfolio` (Pillow-palet + vision-beschrijving, cache in `works.analysis`), `genereer_beelden`
  (zelfde prompt+seed, sterktes 0..2, 0 = zonder LoRA) en `toon_beelden`. Max 5 tool-rondes, GPU-wissel
  tussen Ollama en de beeldserver per stap, toolfouten gaan als "Fout: ..." terug naar het model.
- `app/util/store.py`: tabel `conversations` (messages JSONB), kolommen `works.analysis`,
  `generations.lora_scale` en `generations.conversation_id` (cascade). Functies `add_conversation`,
  `list_conversations`, `get_conversation`, `add_messages`, `chat_busy`, `delete_conversation`,
  `set_work_analysis`. `list_generations`/`delete_generation` weg.
- `app/routes/ai.py`: `/api/conversations` (GET, POST, GET/DELETE `<id>`, POST `<id>/messages` met 409
  als er al een antwoord loopt). Weg: `/api/generations` en `/api/chat`.
- `app/util/scheduler.py`: `RUN = {chat: sparring.run, train}`, `SERVICE["chat"]` vraagt Ollama en
  beeldserver; `_generate`/`_chat` weg; taken van een onbekend soort gaan bij `recover()` op error.
- `app/util/inference/ollama.py`: `chat()` geeft het hele bericht terug (met `tool_calls`).
- Frontend: AI Atelier, Inspiratie en Overzicht weg. Nav = Mijn portfolio, Sparringpartner, Instellingen.
  Nieuw `pages/Sparring.jsx` (gesprekken, beelden naast elkaar, "Hoe kwam dit tot stand?", spiegelpaneel,
  werkvormen als startknoppen, "Dat herken ik niet", gesprek verwijderen). `Loras.jsx` staat nu onderaan
  `Portfolio.jsx`. Routes `#/sparring/<id>`, `#/sparring/lora/<id>`, `#/sparring/werk/<id>`.
  `TaskStatus` toont alleen trainingen. Dode CSS (atelier, inspiratie, overzicht) weg.
- `requirements.txt`: `pillow` expliciet. `.env.example`: `CHAT_MODEL`. Op de node: `qwen3-vl:8b` gepulld.
- Check: `python -m tests.test_sparring` en `cd FrontEnd && npm run build`.

## V1 - 2026-11-17
- Postgres in `docker-compose.yml`: service `db` (postgres:17-alpine, volume `pgdata`, healthcheck,
  127.0.0.1:5432). Backend wacht op `db` en krijgt `DATABASE_URL` naar `db`. `.env.example`: `DB_PATH`
  weg, `POSTGRES_PASSWORD` erbij.
- SQLite weg: `app/util/litesqldb.py` → `app/util/store.py` op Postgres (zelfde functies). `user_id` is
  nu `users.id` met `ON DELETE CASCADE`; `tags TEXT[]`, `payload/result JSONB`, tijden `TIMESTAMPTZ`.
  Nieuw: `store.initialize()` (in `lifespan`) en `store.unused_shas()`. Imports aangepast in routes,
  scheduler, trainer en `inference/nodes.py`.
- `app/util/users.py`: `current_user` haalt de gebruiker uit het Bearer-token (401 zonder geldig
  token); `image_user` accepteert ook `?token=` op `GET /api/portfolio/images/{name}`.
  `unauthorized()` verhuisd hierheen uit `app/routes/auth.py`.
- `DELETE /auth/me` ruimt ook de map `PORTFOLIO_DIR/<id>` en ongebruikte LoRA-bestanden op
  (`drop_lora_file()` uit `remove_lora` in `app/routes/ai.py` gehaald).
- Frontend: loginscherm `src/pages/Login.jsx`, `src/services/auth.js` (token in localStorage,
  `imageUrl()`), `request()` stuurt `Authorization` en logt uit bij 401. Gebruikersnaam in de header,
  Uitloggen in Instellingen. `/auth` wordt doorgestuurd in `nginx.conf` en `vite.config.js`.
- Tests: nieuw `tests/test_store.py` (integratie op Postgres); `tests/test_app.py` patcht
  `store.initialize`.
- Check: `python -m pytest tests` (met `DATABASE_URL` en `MFA_ENCRYPTION_KEY`) en
  `cd FrontEnd && npm run build`.
