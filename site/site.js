function pickOS(os) {
  for (const button of document.querySelectorAll("[data-os]")) button.setAttribute("aria-pressed", String(button.dataset.os === os));
  for (const element of document.querySelectorAll("[data-show]")) element.hidden = element.dataset.show !== os;
  for (const code of document.querySelectorAll("code[data-win]")) code.textContent = code.dataset[os];
}
for (const button of document.querySelectorAll("[data-os]")) button.addEventListener("click", () => pickOS(button.dataset.os));
pickOS(/Mac|Linux|X11|CrOS/.test(navigator.userAgent) ? "unix" : "win");
// Screen readers announce this, because they may not notice a button's own text changing.
const copyStatus = document.getElementById("copyStatus");
for (const button of document.querySelectorAll("[data-copy]")) {
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.previousElementSibling.textContent);
      button.textContent = copyStatus.textContent = "Copied";
    } catch {
      button.textContent = "Select it";
      copyStatus.textContent = "Couldn't copy. Select the command instead.";
    }
    setTimeout(() => (button.textContent = "Copy", copyStatus.textContent = ""), 1600);
  });
}
