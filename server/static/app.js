// Skrip server minimal: umpan balik unggah tanpa membuka jalur XHR baru.
document.addEventListener("DOMContentLoaded", function () {
  var form = document.getElementById("upload-form");
  var hint = document.getElementById("upload-hint");
  if (!form || !hint) return;
  form.addEventListener("submit", function () {
    hint.hidden = false;
    var button = form.querySelector("button[type=submit]");
    if (button) {
      button.disabled = true;
      button.textContent = "Mengunggah…";
    }
  });
});
