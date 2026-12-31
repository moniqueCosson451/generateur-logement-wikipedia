"use strict";

const form = document.getElementById("formulaire");
const input = document.getElementById("code");
const generate = document.getElementById("generer");
const pending = document.getElementById("attente");
const error = document.getElementById("erreur");
const result = document.getElementById("resultat");
const code = document.getElementById("wikicode");
const copy = document.getElementById("copier");
const copyStatus = document.getElementById("copie-etat");
const commune = document.getElementById("commune");
const departement = document.getElementById("departement");
const annee = document.getElementById("annee");

copy.hidden = false;

function clearResult() {
  result.hidden = true;
  code.value = "";
  copyStatus.textContent = "Vérifiez le résultat, puis collez-le dans le code source de l'article.";
  copyStatus.classList.remove("success");
}

function showError(message) {
  error.textContent = message;
  error.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (generate.disabled) return;
  const saisie = input.value.trim().toUpperCase();
  input.value = saisie;
  error.hidden = true;
  error.textContent = "";
  clearResult();
  if (!/^(?:[0-9]{5}|2[AB][0-9]{3})$/.test(saisie)) {
    showError("Saisissez un code Insee de commune à cinq caractères.");
    return;
  }
  input.disabled = true;
  generate.disabled = true;
  pending.hidden = false;
  form.setAttribute("aria-busy", "true");
  try {
    const response = await fetch(form.dataset.api, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({code: saisie})
    });
    let data;
    try {
      data = await response.json();
    } catch (e) {
      throw new Error("Le serveur n'a pas renvoyé un résultat exploitable. Réessayez ultérieurement.");
    }
    if (!response.ok || data.erreur) {
      throw new Error(data.erreur || "La génération a échoué.");
    }
    // Les données et le wikicode sont affichés comme texte, jamais comme HTML.
    commune.textContent = data.commune;
    departement.textContent = data.departement;
    annee.textContent = "Données " + data.annee;
    code.value = data.wikicode;
    result.hidden = false;
    copy.focus({preventScroll: true});
  } catch (e) {
    showError(e instanceof TypeError
      ? "La connexion au serveur a échoué. Vérifiez votre connexion et réessayez."
      : e.message);
  } finally {
    pending.hidden = true;
    input.disabled = false;
    generate.disabled = false;
    form.removeAttribute("aria-busy");
  }
});

copy.addEventListener("click", async () => {
  const contenu = code.value;
  if (!contenu) return;
  let copied = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(contenu);
      copied = true;
    }
  } catch (e) {
    // Certains navigateurs refusent l'accès automatique au presse-papiers.
  }
  if (!copied) {
    code.focus();
    code.select();
    code.setSelectionRange(0, contenu.length);
    try {
      copied = document.execCommand("copy");
    } catch (e) {}
  }
  if (copied) {
    copyStatus.textContent = "Wikicode copié. Collez-le dans Wikipédia (Ctrl+V ou Cmd+V).";
    copyStatus.classList.add("success");
  } else {
    copyStatus.textContent = "Le texte est sélectionné. Copiez-le avec Ctrl+C ou Cmd+C.";
    copyStatus.classList.remove("success");
  }
});
