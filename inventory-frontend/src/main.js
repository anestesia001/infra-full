import "./style.css";

const API = "/api";

const statuses = {
    available: "Доступно",
    in_use: "Используется",
    maintenance: "Обслуживание",
    retired: "Списано"
};

const fields = [
    "name",
    "category",
    "serial_number",
    "location",
    "status",
    "description"
];

const element = (id) => document.getElementById(id);


async function apiRequest(path, options = {}) {
    const response = await fetch(`${API}${path}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers
        }
    });

    if (response.status === 204) {
        return null;
    }

    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            data.error || `HTTP ${response.status}`
        );
    }

    return data;
}


function showMessage(message, error = false) {
    const target = element("message");

    target.textContent = message;
    target.className = error ? "error" : "success";
}


function createCell(value) {
    const cell = document.createElement("td");
    cell.textContent = value ?? "";
    return cell;
}


async function loadEquipment() {
    const params = new URLSearchParams();

    const search = element("search").value;
    const status = element("status-filter").value;

    if (search) {
        params.set("search", search);
    }

    if (status) {
        params.set("status", status);
    }

    const equipment = await apiRequest(
        `/equipment?${params.toString()}`
    );

    const tbody = element("equipment-list");

    tbody.replaceChildren();

    for (const item of equipment) {
        const row = document.createElement("tr");

        row.append(
            createCell(item.id),
            createCell(item.name),
            createCell(item.category),
            createCell(item.serial_number),
            createCell(item.location)
        );

        const statusCell = document.createElement("td");

        const badge = document.createElement("span");

        badge.textContent = statuses[item.status];
        badge.className = `status ${item.status}`;

        statusCell.appendChild(badge);
        row.appendChild(statusCell);

        const actions = document.createElement("td");
        actions.className = "actions";

        const editButton = document.createElement("button");

        editButton.textContent = "Изменить";
        editButton.className = "secondary";

        editButton.addEventListener("click", () => {
            editEquipment(item.id);
        });

        const deleteButton = document.createElement("button");

        deleteButton.textContent = "Удалить";
        deleteButton.className = "danger";

        deleteButton.addEventListener("click", () => {
            deleteEquipment(item.id);
        });

        actions.append(editButton, deleteButton);
        row.appendChild(actions);

        tbody.appendChild(row);
    }

    if (equipment.length === 0) {
        const row = document.createElement("tr");
        const cell = createCell("Оборудование не найдено");

        cell.colSpan = 7;

        row.appendChild(cell);
        tbody.appendChild(row);
    }
}


async function loadStats() {
    const stats = await apiRequest("/stats");

    for (const [key, value] of Object.entries(stats)) {
        const target = element(key);

        if (target) {
            target.textContent = value;
        }
    }
}


async function loadVersion() {
    const data = await apiRequest("/version");

    element("service-info").textContent =
        `Version: ${data.version} | ` +
        `Backend: ${data.hostname} | ` +
        `Environment: ${data.environment}`;
}


async function refresh() {
    try {
        await Promise.all([
            loadEquipment(),
            loadStats(),
            loadVersion()
        ]);
    } catch (error) {
        showMessage(error.message, true);
    }
}


function resetForm() {
    element("equipment-form").reset();
    element("equipment-id").value = "";
    element("form-title").textContent =
        "Добавить оборудование";
}


async function editEquipment(id) {
    try {
        const item = await apiRequest(`/equipment/${id}`);

        element("equipment-id").value = item.id;

        for (const field of fields) {
            element(field).value = item[field] ?? "";
        }

        element("form-title").textContent =
            `Редактирование оборудования #${id}`;

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });

    } catch (error) {
        showMessage(error.message, true);
    }
}


async function deleteEquipment(id) {
    if (!window.confirm("Удалить оборудование?")) {
        return;
    }

    try {
        await apiRequest(`/equipment/${id}`, {
            method: "DELETE"
        });

        showMessage("Оборудование удалено");

        await refresh();

    } catch (error) {
        showMessage(error.message, true);
    }
}


element("equipment-form").addEventListener(
    "submit",
    async (event) => {
        event.preventDefault();

        const id = element("equipment-id").value;
        const data = {};

        for (const field of fields) {
            data[field] = element(field).value;
        }

        try {
            await apiRequest(
                id ? `/equipment/${id}` : "/equipment",
                {
                    method: id ? "PUT" : "POST",
                    body: JSON.stringify(data)
                }
            );

            resetForm();

            showMessage("Данные сохранены");

            await refresh();

        } catch (error) {
            showMessage(error.message, true);
        }
    }
);


element("cancel-edit").addEventListener(
    "click",
    resetForm
);

element("refresh").addEventListener(
    "click",
    refresh
);

element("status-filter").addEventListener(
    "change",
    refresh
);

element("search").addEventListener(
    "change",
    refresh
);

refresh();