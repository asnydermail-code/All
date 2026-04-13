const WORK_CATEGORIES = [
    "Leads & Prospecting",
    "Client Follow-ups",
    "Deals & Pipeline",
    "Meetings & Calls",
    "Reports & Admin",
];

const PERSONAL_CATEGORIES = [
    "Health & Fitness",
    "Relationships",
];

let allTodos = [];
let currentFilter = "all";

// --- DOM refs ---
const form = document.getElementById("task-form");
const titleInput = document.getElementById("task-title");
const categorySelect = document.getElementById("task-category");
const prioritySelect = document.getElementById("task-priority");
const workTasksEl = document.getElementById("work-tasks");
const personalTasksEl = document.getElementById("personal-tasks");
const workGroupEl = document.getElementById("work-group");
const personalGroupEl = document.getElementById("personal-group");
const progressBarsEl = document.getElementById("progress-bars");
const totalTasksEl = document.getElementById("total-tasks");
const completedTasksEl = document.getElementById("completed-tasks");
const overallPercentEl = document.getElementById("overall-percent");

// --- API helpers ---
async function api(url, options = {}) {
    const res = await fetch(url, {
        headers: { "Content-Type": "application/json" },
        ...options,
    });
    return res.json();
}

async function loadTodos() {
    allTodos = await api("/api/todos");
    render();
}

async function addTodo(title, category, priority) {
    await api("/api/todos", {
        method: "POST",
        body: JSON.stringify({ title, category, priority }),
    });
    await loadTodos();
}

async function toggleTodo(id, completed) {
    await api(`/api/todos/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ completed: !completed }),
    });
    await loadTodos();
}

async function deleteTodo(id) {
    await api(`/api/todos/${id}`, { method: "DELETE" });
    await loadTodos();
}

// --- Rendering ---
function getFilteredTodos() {
    switch (currentFilter) {
        case "work":
            return allTodos.filter(t => WORK_CATEGORIES.includes(t.category));
        case "personal":
            return allTodos.filter(t => PERSONAL_CATEGORIES.includes(t.category));
        case "active":
            return allTodos.filter(t => !t.completed);
        case "completed":
            return allTodos.filter(t => t.completed);
        default:
            return allTodos;
    }
}

function createTaskElement(todo) {
    const item = document.createElement("div");
    item.className = `task-item${todo.completed ? " completed" : ""}`;

    item.innerHTML = `
        <div class="task-checkbox" data-id="${todo.id}" data-completed="${todo.completed}"></div>
        <div class="task-body">
            <div class="task-title">${escapeHtml(todo.title)}</div>
            <div class="task-meta">
                <span class="task-category-badge">${escapeHtml(todo.category)}</span>
                <span class="priority-badge ${todo.priority}">${todo.priority}</span>
            </div>
        </div>
        <button class="task-delete" data-id="${todo.id}" title="Delete">&times;</button>
    `;

    item.querySelector(".task-checkbox").addEventListener("click", () => {
        toggleTodo(todo.id, todo.completed);
    });

    item.querySelector(".task-delete").addEventListener("click", () => {
        deleteTodo(todo.id);
    });

    return item;
}

function renderTasks() {
    const filtered = getFilteredTodos();

    const workTodos = filtered.filter(t => WORK_CATEGORIES.includes(t.category));
    const personalTodos = filtered.filter(t => PERSONAL_CATEGORIES.includes(t.category));

    // Sort: incomplete first, then by priority (high > medium > low)
    const priorityOrder = { high: 0, medium: 1, low: 2 };
    const sort = (a, b) => {
        if (a.completed !== b.completed) return a.completed ? 1 : -1;
        return (priorityOrder[a.priority] || 1) - (priorityOrder[b.priority] || 1);
    };

    workTodos.sort(sort);
    personalTodos.sort(sort);

    workTasksEl.innerHTML = "";
    personalTasksEl.innerHTML = "";

    if (workTodos.length === 0) {
        workTasksEl.innerHTML = '<div class="empty-state">No work tasks yet</div>';
    } else {
        workTodos.forEach(t => workTasksEl.appendChild(createTaskElement(t)));
    }

    if (personalTodos.length === 0) {
        personalTasksEl.innerHTML = '<div class="empty-state">No personal tasks yet</div>';
    } else {
        personalTodos.forEach(t => personalTasksEl.appendChild(createTaskElement(t)));
    }

    // Show/hide groups based on filter
    const hideWork = currentFilter === "personal";
    const hidePersonal = currentFilter === "work";
    workGroupEl.classList.toggle("hidden", hideWork);
    personalGroupEl.classList.toggle("hidden", hidePersonal);
}

function renderProgress() {
    const allCategories = [...WORK_CATEGORIES, ...PERSONAL_CATEGORIES];
    progressBarsEl.innerHTML = "";

    allCategories.forEach(cat => {
        const catTodos = allTodos.filter(t => t.category === cat);
        const total = catTodos.length;
        const done = catTodos.filter(t => t.completed).length;
        const pct = total > 0 ? Math.round((done / total) * 100) : 0;

        const item = document.createElement("div");
        item.className = "progress-item";
        item.innerHTML = `
            <span class="progress-label">${escapeHtml(cat)}</span>
            <div class="progress-bar-track">
                <div class="progress-bar-fill" style="width: ${pct}%"></div>
            </div>
            <span class="progress-stat">${done}/${total}</span>
        `;
        progressBarsEl.appendChild(item);
    });
}

function renderOverallStats() {
    const total = allTodos.length;
    const done = allTodos.filter(t => t.completed).length;
    const pct = total > 0 ? Math.round((done / total) * 100) : 0;

    totalTasksEl.textContent = total;
    completedTasksEl.textContent = done;
    overallPercentEl.textContent = `${pct}%`;
}

function render() {
    renderTasks();
    renderProgress();
    renderOverallStats();
}

function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

// --- Event Listeners ---
form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = titleInput.value.trim();
    const category = categorySelect.value;
    const priority = prioritySelect.value;
    if (!title) return;

    await addTodo(title, category, priority);
    titleInput.value = "";
    titleInput.focus();
});

document.querySelectorAll(".filter-btn").forEach(btn => {
    btn.addEventListener("click", () => {
        document.querySelector(".filter-btn.active").classList.remove("active");
        btn.classList.add("active");
        currentFilter = btn.dataset.filter;
        render();
    });
});

// --- Init ---
loadTodos();
