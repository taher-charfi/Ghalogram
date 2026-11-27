# PDF guide — sources

`../Ghalogram-Architecture-and-Features.pdf` (architecture, pages and features, with screenshots) is generated from `report.html`, in the product's visual identity (green and orange, Poppins, loaded from `software/backend/app/pdf_assets/`). Screenshots are in `img/` as compressed JPEGs.

## Regenerate

1. Start the API with demo data (`ARCHITECTURE.md` §7) and serve the field app's web build on port 8080:
   ```bash
   cd software/field_app && flutter build web
   python -m http.server 8080 --directory software/field_app/build/web
   ```
2. Start a headless Chrome with remote debugging and a fake camera that streams an orchard photo
   (make `tree.mjpeg` by writing one synthetic photo from `software/mock/tree_photos.py`, as JPEG, 60 times into one file):
   ```bash
   chrome --headless=new --remote-debugging-port=9333 --user-data-dir=<temp folder> --hide-scrollbars --use-fake-ui-for-media-stream --use-fake-device-for-media-stream --use-file-for-fake-video-capture=<path>/tree.mjpeg about:blank
   ```
3. From `tools/` (Node 22+), write the raw screenshots to `../shots/` (not committed), then compress them into `../img/`:
   ```bash
   node cdp.mjs steps-web.json           # client report, verification, cooperative space, back-office, phone views
   node cdp.mjs steps-field-photo.json   # field app: home, Canne, Profil, photo-per-tree walk (needs an open visit with consent)
   python to_jpeg.py
   ```
   Pick the walk frames you want from `walk-NN.png` (a plain tree photo, the orange close-photo request, the count) and name them `field-photo-walk`, `field-photo-close`, `field-photo-found`.
4. Wand-mode screens come from the field app's screen test, which renders them with a test-only fake wand:
   ```bash
   cd software/field_app && flutter test test/screens_test.dart --update-goldens   # writes build/screens/*.png
   ```
   They are copied as `field-login`, `field-visits`, `field-prepare`, `field-walk`, `field-sweep`, `field-sweep-done`, `field-walk-dark`, `field-result`.
5. The report PDF pages (`pdf-report-1/2`) are rendered from `GET /public/reports/{token}/pdf` with pypdfium2.
6. Build the PDF:
   ```bash
   node cdp.mjs steps-pdf.json
   ```

Step files: `["viewport", w, h, mobile, scheme]` · `["goto", url, waitMs]` · `["eval", js]` · `["click", x, y]` · `["drag", x1, y1, x2, y2]` · `["upload", x, y, file]` · `["wheel", x, y, dy]` · `["scrollTo", selector, offset]` · `["wait", ms]` · `["shot", file]` · `["pdf", file]`. Coordinates assume a 390 × 844 phone viewport for the field app.
