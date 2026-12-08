"use strict";

const addressField = document.querySelector("#link");
const shortenButton = document.querySelector("#prepare-short-link");

addressField.addEventListener("input", () => addressField.setCustomValidity(""));
shortenButton.addEventListener("click", () => {
  const destination = addressField.value.trim();
  addressField.setCustomValidity(/^https?:\/\//i.test(destination) ? "" : "Введите полный адрес, начиная с https:// или http://.");
  if (!addressField.reportValidity()) return;

  try {
    sessionStorage.setItem("aelprod:pending-destination", destination);
  } catch {
    addressField.setCustomValidity("Откройте «Создать ссылку» и вставьте адрес в кабинете.");
    addressField.reportValidity();
    return;
  }
  window.location.assign("/admin/");
});
shortenButton.hidden = false;
