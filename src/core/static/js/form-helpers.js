// Declarative helpers for the upload and creation forms:
//   <input type="checkbox" data-enables="#submit-btn">
//       enables the matching elements only while checked
//   <input type="checkbox" data-fills="#author-field > input" data-fill-value="name">
//       while checked, puts the value in the target and makes it read-only

function applyEnables(checkbox) {
    document.querySelectorAll(checkbox.dataset.enables).forEach(function (element) {
        element.disabled = !checkbox.checked;
    });
}

function applyFills(checkbox) {
    const target = document.querySelector(checkbox.dataset.fills);
    target.value = checkbox.checked ? checkbox.dataset.fillValue : "";
    target.readOnly = checkbox.checked;
}

document.addEventListener("change", function (event) {
    if (event.target.matches("[data-enables]")) {
        applyEnables(event.target);
    }
    if (event.target.matches("[data-fills]")) {
        applyFills(event.target);
    }
});

// The browser may restore checked boxes when going back to the page
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-enables]").forEach(applyEnables);
    document.querySelectorAll("[data-fills]:checked").forEach(applyFills);
});

// Shows a local file in the container as <img>, <video> or <audio>
function showFilePreview(container, file, tagName, id) {
    const media = document.createElement(tagName);
    media.id = id;
    media.src = URL.createObjectURL(file);
    if (tagName !== "img") {
        media.controls = true;
        media.autoplay = true;
    }
    if (tagName === "video") {
        media.muted = true;
    }
    container.replaceChildren(media);
}
