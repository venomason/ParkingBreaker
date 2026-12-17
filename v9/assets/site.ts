import "./steps";
import "./preview";
const query = <T extends HTMLElement>(s: string) =>
  document.querySelector<T>(s);
query("[data-error]")?.focus();
if (query("[data-wait]")) {
  const url = new URL(location.href);
  const count = Number(url.searchParams.get("check") || 0);
  if (count < 35)
    setTimeout(
      () => {
        url.searchParams.set("check", String(count + 1));
        location.replace(url);
      },
      count < 5 ? 1500 : 4500,
    );
}
const form = query<HTMLFormElement>("[data-commit]");
const track = query<HTMLElement>(".slide");
if (form && track) {
  const checkPages = Array.from(
    document.querySelectorAll<HTMLImageElement>(".pages img"),
  );
  let ready = false;
  Promise.all(checkPages.map((img) => img.decode()))
    .then(() => {
      ready = true;
    })
    .catch(() => {
      const error = query("[data-proof-error]");
      if (error) error.hidden = false;
    });
  form.addEventListener("submit", (e) => {
    if (!ready) {
      e.preventDefault();
      e.stopImmediatePropagation();
      const error = query("[data-proof-error]");
      if (error) error.hidden = false;
    }
  });
  track.hidden = false;
  const thumb = track.querySelector("i")!;
  const button = form.querySelector("button")!;
  const method = form.querySelector<HTMLInputElement>("[name=method]")!;
  button.classList.add("alt");
  let start = 0;
  let target = 0;
  let pointer = -1;
  function reset() {
    pointer = -1;
    thumb.style.transform = "";
    track!.querySelector("span")!.style.opacity = "1";
  }
  thumb.addEventListener("pointerdown", (e) => {
    if (!e.isPrimary || e.button !== 0 || pointer !== -1) return;
    pointer = e.pointerId;
    start = e.clientX;
    target = track.clientWidth - thumb.offsetWidth - 12;
    thumb.setPointerCapture(pointer);
  });
  thumb.addEventListener("pointermove", (e) => {
    if (pointer !== e.pointerId) return;
    const distance = Math.max(0, Math.min(target, e.clientX - start));
    thumb.style.transform = "translateX(" + distance + "px)";
    track.querySelector("span")!.style.opacity = String(
      Math.max(0, 1 - (distance * 3) / target),
    );
  });
  thumb.addEventListener("pointerup", (e) => {
    if (pointer !== e.pointerId) return;
    const complete = e.clientX - start >= target * 0.95;
    reset();
    if (complete && form.reportValidity()) {
      method.value = "slide";
      form.requestSubmit();
    }
  });
  thumb.addEventListener("lostpointercapture", reset);
  thumb.addEventListener("pointercancel", reset);
}
for (const f of document.querySelectorAll<HTMLFormElement>(
  "form:not(#payment)",
)) {
  f.addEventListener("submit", () => {
    if (f.querySelector("button[name]")) return;
    f.querySelectorAll("button").forEach((b) => (b.disabled = true));
  });
}
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.replace(location.href);
});
type PaymentField = { mount: (s: string) => void };
type StripeAdapter = {
  elements: (args: { clientSecret: string }) => {
    create: (type: string) => PaymentField;
  };
  confirmPayment: (params: object) => Promise<{ error?: { message: string } }>;
};
declare const Stripe: (key: string) => StripeAdapter;
function loadPayment() {
  const p = query<HTMLFormElement>("#payment");
  if (!p) return;
  const message = query("#payment-message")!;
  if (typeof Stripe !== "function") {
    message.textContent = "Payment fields could not load. Please try again.";
    return;
  }
  const stripe = Stripe(p.dataset.public!);
  const elements = stripe.elements({ clientSecret: p.dataset.secret! });
  elements.create("payment").mount("#payment-field");
  const submit = p.querySelector("button")!;
  submit.disabled = false;
  p.onsubmit = async (e) => {
    e.preventDefault();
    submit.disabled = true;
    const result = await stripe
      .confirmPayment({
        elements,
        confirmParams: { return_url: location.origin + location.pathname },
        redirect: "if_required",
      })
      .catch(() => ({
        error: { message: "Check the order status before retrying." },
      }));
    if (result.error) {
      message.textContent = result.error.message;
      submit.disabled = false;
    } else {
      message.textContent = "Checking authorization…";
      setTimeout(() => location.reload(), 16000);
    }
  };
}
if (new URL(location.href).searchParams.has("payment_intent_client_secret"))
  history.replaceState({}, "", location.pathname);
window.addEventListener("DOMContentLoaded", loadPayment);

// Keep the browser's submitted FileList in the same order as the visible list.
const fileInput = query<HTMLInputElement>("input[name=evidence]");
const fileList = query<HTMLOListElement>("[data-evidence]");
if (fileInput && fileList && typeof DataTransfer !== "undefined") {
  function showFiles() {
    const files = Array.from(fileInput!.files || []);
    fileList!.replaceChildren();
    files.forEach((file, i) => {
      const item = document.createElement("li");
      const name = document.createElement("span");
      name.textContent = file.name;
      item.append(name);
      for (const [label, offset] of [
        ["Up", -1],
        ["Down", 1],
        ["Remove", 0],
      ] as const) {
        const target = i + offset;
        const b = document.createElement("button");
        b.type = "button";
        b.className = "plain";
        b.textContent = label;
        b.setAttribute("aria-label", label + " · " + file.name);
        b.disabled = target < 0 || target >= files.length;
        b.onclick = () => {
          const next = files.slice();
          next.splice(i, 1);
          if (offset) next.splice(target, 0, file);
          const transfer = new DataTransfer();
          next.forEach((f) => transfer.items.add(f));
          fileInput!.files = transfer.files;
          fileInput!.dispatchEvent(new Event("input", { bubbles: true }));
          showFiles();
          const current = fileList!.children[Math.min(target, next.length - 1)];
          (
            current?.querySelector<HTMLButtonElement>("button:enabled") ||
            fileInput!
          ).focus();
        };
        item.append(b);
      }
      fileList!.append(item);
    });
  }
  fileInput.addEventListener("change", showFiles);
}
