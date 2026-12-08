"use strict";

const feedback = document.querySelector("#feedback");
const dialog = document.querySelector("#qr-dialog");
const canvas = document.querySelector("#qr-canvas");
const qrDownload = document.querySelector("#qr-download");
const qrUrl = document.querySelector("#qr-url");
const destinationField = document.querySelector('.issue-form input[name="destination"]');

try {
  const pendingDestination = sessionStorage.getItem("aelprod:pending-destination");
  if (pendingDestination !== null) {
    sessionStorage.removeItem("aelprod:pending-destination");
    if (destinationField && !destinationField.value) destinationField.value = pendingDestination;
  }
} catch {
  // The address can still be pasted directly into the form.
}

document.querySelectorAll(".copy").forEach((button) => {
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.url);
      feedback.textContent = "Ссылка скопирована.";
    } catch {
      feedback.textContent = button.dataset.url;
    }
  });
});

document.querySelectorAll(".qr").forEach((button) => {
  button.addEventListener("click", () => {
    const url = button.dataset.url;
    const code = qrcode(0, "M");
    code.addData(url, "Byte");
    code.make();

    const size = code.getModuleCount();
    const margin = 4;
    const scale = 12;
    canvas.width = (size + margin * 2) * scale;
    canvas.height = canvas.width;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#000";
    for (let row = 0; row < size; row += 1) {
      for (let col = 0; col < size; col += 1) {
        if (code.isDark(row, col)) {
          ctx.fillRect((margin + col) * scale, (margin + row) * scale, scale, scale);
        }
      }
    }

    qrDownload.href = canvas.toDataURL("image/png");
    qrDownload.download = "aelprod-" + button.dataset.code + ".png";
    qrUrl.textContent = url;
    dialog.showModal();
  });
});
