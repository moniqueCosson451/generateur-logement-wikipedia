/* Contrôles de logique JavaScript sans navigateur (Node.js, facultatif).
   Ils vérifient les interactions simulées, pas le vrai presse-papiers. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function element() {
  const handlers = {};
  return {
    value: "", textContent: "", hidden: false, disabled: false,
    dataset: {api: "/api/logement"},
    classList: {add() {}, remove() {}},
    addEventListener(name, callback) { handlers[name] = callback; },
    focus() {}, select() { this.selected = true; }, setSelectionRange() {},
    setAttribute() {}, removeAttribute() {},
    async fire(name) { return handlers[name]({preventDefault() {}}); }
  };
}

(async () => {
  const ids = ["formulaire", "code", "generer", "attente", "erreur", "resultat", "wikicode", "copier", "copie-etat", "commune", "departement", "annee"];
  const elements = Object.fromEntries(ids.map(id => [id, element()]));
  let clipboard = "", posted, fail = false, rejectClipboard = false;
  const code = "=== Logement ===\n<ref name=LOGT1 group=I/>\n";
  const document = {
    getElementById: id => elements[id],
    execCommand: () => false
  };
  const navigator = {clipboard: {async writeText(s) {
    if (rejectClipboard) throw new Error("Permission denied");
    clipboard = s;
  }}};
  const context = {
    document, navigator, window: {isSecureContext: true},
    fetch: async (url, options) => {
      assert.equal(url, "/api/logement");
      posted = JSON.parse(options.body);
      if (fail) return {ok: false, json: async () => ({erreur: "Données indisponibles"})};
      return {ok: true, json: async () => ({
        commune: "La Flamengrie", departement: "Nord", annee: 2023, wikicode: code
      })};
    }
  };
  const source = fs.readFileSync(path.join(__dirname, "../static/app.js"), "utf8");
  vm.runInNewContext(source, context);
  elements.code.value = "59232";
  await elements.formulaire.fire("submit");
  assert.equal(posted.code, "59232");
  assert.equal(elements.resultat.hidden, false);
  assert.equal(elements.annee.textContent, "Données 2023");
  assert.equal(elements.wikicode.value, code);
  await elements.copier.fire("click");
  assert.equal(clipboard, code);
  assert.match(elements["copie-etat"].textContent, /Wikicode copié/);

  rejectClipboard = true;
  await elements.copier.fire("click");
  assert.equal(elements.wikicode.selected, true);
  assert.match(elements["copie-etat"].textContent, /texte est sélectionné/);

  fail = true;
  elements.code.value = "99999";
  await elements.formulaire.fire("submit");
  assert.equal(elements.resultat.hidden, true);
  assert.equal(elements.wikicode.value, "");
  assert.equal(elements.erreur.hidden, false);
  assert.match(elements.erreur.textContent, /Données indisponibles/);
  assert.equal(elements.generer.disabled, false);

  elements.code.value = "abc";
  await elements.formulaire.fire("submit");
  assert.match(elements.erreur.textContent, /cinq caractères/);

  console.log("Logique JS : génération, copie simulée, repli manuel et erreurs OK.");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
