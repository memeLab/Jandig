function closeAllMenus() {
    document.querySelectorAll(".action-menu-dropdown.open").forEach(function (d) {
        d.classList.remove("open");
        d.parentElement.classList.remove("menu-active");
    });
}

// buttons: [{label, className, onClick}]; the dialog closes after any button
function showActionModal(message, buttons) {
    const dialog = document.createElement("dialog");
    dialog.className = "action-modal";
    dialog.innerHTML =
        '<div class="action-modal-box"><p></p><div class="action-modal-buttons"></div></div>';
    dialog.querySelector("p").textContent = message;
    const buttonRow = dialog.querySelector(".action-modal-buttons");
    buttons.forEach(function (button) {
        const element = document.createElement("button");
        element.type = "button";
        element.className = "action-modal-btn " + button.className;
        element.textContent = button.label;
        element.addEventListener("click", function () {
            dialog.close();
            if (button.onClick) {
                button.onClick();
            }
        });
        buttonRow.appendChild(element);
    });
    // The box fills the dialog, so a click on the dialog itself is on the backdrop
    dialog.addEventListener("click", function (e) {
        if (e.target === dialog) {
            dialog.close();
        }
    });
    dialog.addEventListener("close", function () {
        dialog.remove();
    });
    document.body.appendChild(dialog);
    dialog.showModal();
}

function showInfoModal(reason) {
    showActionModal(reason, [{ label: "OK", className: "action-modal-btn-ok" }]);
}

function showConfirmModal(message, form) {
    showActionModal(message, [
        { label: "Cancel", className: "action-modal-btn-cancel" },
        {
            label: "Delete",
            className: "action-modal-btn-confirm",
            onClick: function () {
                form.submit();
            },
        },
    ]);
}

document.addEventListener("DOMContentLoaded", function () {
    // Use capturing phase so this fires BEFORE the htmx and modal handlers on parent elements
    document.addEventListener("click", function (e) {
        const menuContainer = e.target.closest(".action-menu-container");

        // Any click inside the menu container: stop propagation to prevent
        // parent handlers (the item's HTMX modal trigger) from firing
        if (menuContainer) {
            e.stopPropagation();

            const trigger = e.target.closest(".action-menu-trigger");
            if (trigger) {
                e.preventDefault();
                const dropdown = trigger.nextElementSibling;
                const container = trigger.parentElement;
                // Close any other open menus first
                document.querySelectorAll(".action-menu-dropdown.open").forEach(function (d) {
                    if (d !== dropdown) {
                        d.classList.remove("open");
                        d.parentElement.classList.remove("menu-active");
                    }
                });
                dropdown.classList.toggle("open");
                container.classList.toggle("menu-active");
                return;
            }

            // Handle disabled menu item click
            const disabledItem = e.target.closest(".action-menu-item[data-disabled]");
            if (disabledItem) {
                e.preventDefault();
                closeAllMenus();
                showInfoModal(disabledItem.dataset.reason);
                return;
            }

            // Handle delete confirmation
            const deleteItem = e.target.closest(".action-menu-item.action-menu-delete:not(.disabled)");
            if (deleteItem) {
                e.preventDefault();
                closeAllMenus();
                showConfirmModal(deleteItem.dataset.confirm, deleteItem.form);
                return;
            }

            // For enabled Edit/Preview links: allow normal navigation (no preventDefault)
            return;
        }

        // Click outside any menu: close all menus
        closeAllMenus();
    }, true);  // true = capturing phase
});
