// Shared behaviour for native <dialog> modals:
//   [data-opens-modal="<dialog id>"]  opens that dialog
//   [data-close-modal]                closes the dialog it is in
//   <dialog data-htmx-modal>          opens when HTMX swaps content into it and
//                                     is emptied on close, which stops any media
// Clicking the backdrop closes any dialog. Dialogs have no padding of their own,
// so a click that lands on the <dialog> element itself is on the backdrop.
// Listeners live on document, so this works from <head> and after HTMX swaps.

let pressedOnBackdrop = false;

document.addEventListener("pointerdown", function (event) {
    // Avoid closing when a drag (e.g. selecting text) starts inside and ends outside
    pressedOnBackdrop = event.target instanceof HTMLDialogElement;
});

document.addEventListener("click", function (event) {
    const opener = event.target.closest("[data-opens-modal]");
    if (opener) {
        document.getElementById(opener.dataset.opensModal).showModal();
        return;
    }
    const closer = event.target.closest("[data-close-modal]");
    if (closer) {
        closer.closest("dialog").close();
        return;
    }
    if (pressedOnBackdrop && event.target instanceof HTMLDialogElement) {
        event.target.close();
    }
});

document.addEventListener("htmx:after:swap", function (event) {
    const dialog = event.detail.ctx.target;
    // after:swap also fires when nothing was swapped (e.g. a 4xx/5xx kept out by
    // htmx's noSwap config), so only open once the dialog actually has content
    if (dialog.matches("dialog[data-htmx-modal]") && !dialog.open && dialog.childElementCount > 0) {
        dialog.showModal();
    }
});

// "close" does not bubble, so listen in the capture phase
document.addEventListener("close", function (event) {
    if (event.target.matches("dialog[data-htmx-modal]")) {
        event.target.replaceChildren();
    }
}, true);
