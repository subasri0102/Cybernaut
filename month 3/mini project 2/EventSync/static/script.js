
document.addEventListener("DOMContentLoaded", () => {
    const flashMessages = document.querySelectorAll(".flash-message");

    flashMessages.forEach((message) => {
        const closeButton = message.querySelector(".flash-close");

        if (closeButton) {
            closeButton.addEventListener("click", () => {
                message.remove();
            });
        }

        setTimeout(() => {
            if (message.isConnected) {
                message.style.opacity = "0";
                message.style.transform = "translateX(20px)";

                setTimeout(() => {
                    message.remove();
                }, 300);
            }
        }, 5500);
    });

    const forms = document.querySelectorAll("form");

    forms.forEach((form) => {
        form.addEventListener("submit", () => {
            const inputs = form.querySelectorAll("input");

            inputs.forEach((input) => {
                if (input.type !== "password") {
                    input.value = input.value.trim();
                }
            });

            const submitButton = form.querySelector(
                'button[type="submit"], input[type="submit"]'
            );

            if (submitButton) {
                submitButton.disabled = true;

                if (submitButton.tagName === "BUTTON") {
                    submitButton.textContent = "Processing...";
                } else {
                    submitButton.value = "Processing...";
                }
            }
        });
    });

    const currentPath = window.location.pathname;

    document.querySelectorAll(".nav-links a").forEach((link) => {
        const linkPath = new URL(link.href).pathname;

        if (linkPath === currentPath) {
            link.classList.add("active");
        }
    });
});
