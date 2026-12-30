// Picking repository items inside a selection dialog. The chosen ids are kept,
// comma separated, in a hidden input, which is the single source of truth:
//   <dialog data-picker-input="#id_artworks" data-picker-multiple>
// Picked items get the "selected" class, and every change fires "change" on
// the input so pages can re-validate their submit button.

function pickerInput(dialog) {
    return document.querySelector(dialog.dataset.pickerInput);
}

function pickedIds(input) {
    return input.value.split(",").filter(Boolean);
}

function itemId(item) {
    return item.id.slice(item.id.lastIndexOf("-") + 1);
}

function markPickedItems() {
    document.querySelectorAll("[data-picker-input]").forEach(function (dialog) {
        const input = pickerInput(dialog);
        if (!input) {
            return;
        }
        const ids = pickedIds(input);
        dialog.querySelectorAll(".repository-item").forEach(function (item) {
            item.classList.toggle("selected", ids.includes(itemId(item)));
        });
    });
}

document.addEventListener("click", function (event) {
    const item = event.target.closest("[data-picker-input] .repository-item");
    if (!item) {
        return;
    }
    const dialog = item.closest("[data-picker-input]");
    const input = pickerInput(dialog);
    if (!input) {
        return;
    }
    const id = itemId(item);
    let ids = pickedIds(input);
    if ("pickerMultiple" in dialog.dataset) {
        ids = ids.includes(id) ? ids.filter(function (i) { return i !== id; }) : ids.concat(id);
    } else {
        ids = [id];
    }
    input.value = ids.join(",");
    markPickedItems();
    input.dispatchEvent(new Event("change", { bubbles: true }));
});

document.addEventListener("DOMContentLoaded", markPickedItems);
// Pagination and search swap in new items that need their highlight. Wait for
// the settle step, because HTMX resets the attributes of items whose id was
// already on the page, and that would drop the class again.
document.addEventListener("htmx:after:settle", markPickedItems);
