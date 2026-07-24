// Small vanilla JS helpers - no frameworks, no build step.

document.addEventListener("DOMContentLoaded", function () {
    var refreshForm = document.querySelector('form[action$="/refresh"]');

    if (refreshForm) {
        refreshForm.addEventListener("submit", function () {
            var button = refreshForm.querySelector("button");
            if (button) {
                button.disabled = true;
                button.textContent = "Refreshing...";
            }
        });
    }
});
