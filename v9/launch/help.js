const example = document.querySelector("#sample-letter"),
  openButton = document.querySelector("[data-example]");
if (example && openButton && typeof example.showModal === "function") {
  openButton.hidden = false;
  openButton.onclick = () => example.showModal();
  example.querySelector("[data-close]").onclick = () => example.close();
}
