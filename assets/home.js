"use strict";

const linkForm = document.querySelector("#link-entry");
const addressField = document.querySelector("#link");
const submitButton = document.querySelector("#submit-link");
const pasteButton = document.querySelector("#paste-link");
const clearButton = document.querySelector("#clear-link");
const feedback = document.querySelector("#link-feedback");
const shortHosts = new Set([...linkForm.dataset.shortHosts.split(" "), window.location.hostname]);
const shortCode = /^[a-z0-9][a-z0-9-]{0,47}$/;

function linkAction(text) {
  if (shortCode.test(text)) return "check";
  if (!text || text.length > addressField.maxLength || text.startsWith("/") || /\s|\\/.test(text)) return null;
  const absolute = /^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : "https://" + text;
  if (!/^https?:\/\/[^/]/i.test(absolute)) return null;
  try {
    const url = new URL(absolute);
    const hostname = url.hostname.replace(/\.$/, "");
    if (url.username || url.password) return null;
    if (shortHosts.has(hostname)) return "check";
    if (hostname.includes(".") || hostname.startsWith("[")) return "shorten";
  } catch {
    // Let the form show the address error.
  }
  return null;
}

function updateAction() {
  const action = linkAction(addressField.value.trim());
  const checking = action === "check";
  submitButton.textContent = checking ? "Проверить" : "Сократить";
  linkForm.action = checking ? "/check" : "/api/shorten";
  linkForm.method = checking ? "get" : "post";
  pasteButton.hidden = Boolean(addressField.value);
  clearButton.hidden = !addressField.value;
  return action;
}

function showFeedback(message = "", state = "") {
  feedback.textContent = message;
  feedback.dataset.state = state;
  if (state === "error") addressField.setAttribute("aria-invalid", "true");
  else addressField.removeAttribute("aria-invalid");
}

function changeAddress() {
  showFeedback();
  updateAction();
}

linkForm.addEventListener("submit", (event) => {
  if (updateAction()) return;
  event.preventDefault();
  showFeedback("Вставьте адрес страницы или короткую ссылку Аэлиты.", "error");
  addressField.focus();
});

pasteButton.addEventListener("click", async () => {
  const previous = addressField.value;
  try {
    const text = (await navigator.clipboard.readText()).trim();
    if (addressField.value !== previous) return;
    if (text) {
      addressField.value = text;
      changeAddress();
    } else {
      showFeedback("Скопируйте ссылку и нажмите «Вставить».");
    }
  } catch {
    showFeedback("Откройте меню поля и выберите «Вставить».");
  }
  addressField.focus();
});

clearButton.addEventListener("click", () => {
  addressField.value = "";
  changeAddress();
  addressField.focus();
});

addressField.addEventListener("input", changeAddress);
window.addEventListener("pageshow", updateAction);
updateAction();
