// Shared JavaScript for all CareBridge pages


// Open and close the sidebar on small screens
document.querySelectorAll("[data-menu-open]").forEach(function (button) {
    button.addEventListener("click", function () {
        document.body.classList.add("menu-open");
    });
});

document.querySelectorAll("[data-menu-close], .sidebar a").forEach(function (item) {
    item.addEventListener("click", function () {
        document.body.classList.remove("menu-open");
    });
});

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        document.body.classList.remove("menu-open");
    }
});


// Close buttons on flash messages
document.querySelectorAll(".flash-close").forEach(function (button) {
    button.addEventListener("click", function () {
        button.parentElement.remove();
    });
});


// Show or hide a password
// Add data-toggle-password="inputId" to a button
document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
    const input = document.getElementById(button.dataset.togglePassword);

    button.addEventListener("click", function () {
        const isHidden = input.type === "password";
        input.type = isHidden ? "text" : "password";
        button.textContent = isHidden ? "Hide" : "Show";
    });
});


// Ask before risky actions, and stop double submits
// Add data-confirm="Question?" to a form or a submit button
document.querySelectorAll("form").forEach(function (form) {

    // The symptom form has its own JavaScript
    if (form.id === "symptomForm" || form.method.toLowerCase() !== "post") {
        return;
    }

    form.addEventListener("submit", function (event) {

        const button = event.submitter;
        const question = (button && button.dataset.confirm) || form.dataset.confirm;

        if (question && !confirm(question)) {
            event.preventDefault();
            return;
        }

        if (form.dataset.sending) {
            event.preventDefault();
            return;
        }

        form.dataset.sending = "yes";

        if (button) {
            button.classList.add("is-loading");
        }
    });
});


// Live search for tables
// Add data-table-search="tableId" to a text input
document.querySelectorAll("[data-table-search]").forEach(function (input) {

    const table = document.getElementById(input.dataset.tableSearch);
    const noResults = document.getElementById(input.dataset.tableSearch + "NoResults");

    input.addEventListener("input", function () {

        const text = input.value.trim().toLowerCase();
        let shown = 0;

        table.querySelectorAll("tbody tr[data-row]").forEach(function (row) {
            const match = row.innerText.toLowerCase().includes(text);
            row.hidden = !match;

            if (match) {
                shown++;
            }
        });

        if (noResults) {
            noResults.hidden = shown > 0;
        }
    });
});


// Highlight the sidebar link of the section on screen
const sectionLinks = [];

document.querySelectorAll(".sidebar .side-link").forEach(function (link) {
    if (link.hash && link.pathname === window.location.pathname) {
        const section = document.querySelector(link.hash);

        if (section) {
            sectionLinks.push({ link: link, section: section });
        }
    }
});

if (sectionLinks.length > 0) {

    function updateActiveLink() {
        let current = sectionLinks[0];

        sectionLinks.forEach(function (item) {
            if (item.section.getBoundingClientRect().top < 150) {
                current = item;
            }
        });

        sectionLinks.forEach(function (item) {
            item.link.classList.toggle("active", item === current);
        });
    }

    window.addEventListener("scroll", updateActiveLink);
    updateActiveLink();
}


// Greeting that matches the time of day
document.querySelectorAll("[data-greeting]").forEach(function (element) {

    const hour = new Date().getHours();

    if (hour < 12) {
        element.textContent = "Good morning";
    } else if (hour < 17) {
        element.textContent = "Good afternoon";
    } else {
        element.textContent = "Good evening";
    }
});
