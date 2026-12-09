const appShell = document.querySelector(".app-shell");
const chatBox = document.getElementById("chat-box");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("send-btn");
const messageForm = document.getElementById("message-form");
const conversationList = document.getElementById("conversation-list");
const chatbotLauncher = document.getElementById("chatbot-launcher");

let activeConversationId = null;

function showWelcome() {
    chatBox.innerHTML = "";
    const welcome = document.createElement("div");
    welcome.className = "welcome-card";

    const icon = document.createElement("div");
    icon.className = "welcome-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "✦";

    const heading = document.createElement("h2");
    heading.textContent = "A little mystery, perhaps?";
    const description = document.createElement("p");
    description.textContent = "Ask me for a riddle and I’ll try to stump you.";

    welcome.append(icon, heading, description);
    chatBox.appendChild(welcome);
}

function addMessage(message, role, createdAt, extraClass = "") {
    const bubble = document.createElement("div");
    bubble.className = `message ${role}${extraClass ? ` ${extraClass}` : ""}`;

    const content = document.createElement("span");
    content.textContent = message;
    bubble.appendChild(content);

    if (createdAt) {
        const time = document.createElement("time");
        time.className = "message-time";
        time.dateTime = createdAt;
        time.textContent = new Date(createdAt).toLocaleTimeString([], {
            hour: "numeric",
            minute: "2-digit"
        });
        bubble.appendChild(time);
    }

    chatBox.appendChild(bubble);
    chatBox.scrollTop = chatBox.scrollHeight;
    return bubble;
}

function formatDate(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleDateString([], { month: "short", day: "numeric" });
}

async function loadHistory() {
    try {
        const response = await fetch("/conversations");
        if (!response.ok) throw new Error("Could not load saved conversations.");
        const conversations = await response.json();

        conversationList.innerHTML = "";
        if (conversations.length === 0) {
            const empty = document.createElement("p");
            empty.className = "empty-history";
            empty.textContent = "Your conversations will appear here.";
            conversationList.appendChild(empty);
            return;
        }

        conversations.forEach(conversation => {
            const row = document.createElement("div");
            row.className = "conversation-row";

            const openButton = document.createElement("button");
            openButton.type = "button";
            openButton.className = "conversation-item";
            openButton.dataset.conversationId = conversation.id;
            if (conversation.id === activeConversationId) openButton.classList.add("active");

            const title = document.createElement("span");
            title.className = "conversation-title";
            title.textContent = conversation.title;

            const meta = document.createElement("span");
            meta.className = "conversation-meta";
            meta.textContent = [conversation.preview, formatDate(conversation.updated_at)]
                .filter(Boolean)
                .join(" · ");

            openButton.append(title, meta);
            openButton.addEventListener("click", () => openConversation(conversation.id));

            const deleteButton = document.createElement("button");
            deleteButton.type = "button";
            deleteButton.className = "delete-chat-btn";
            deleteButton.setAttribute("aria-label", `Delete ${conversation.title}`);
            deleteButton.title = "Delete chat";
            deleteButton.textContent = "×";
            deleteButton.addEventListener("click", () => deleteConversation(conversation.id));

            row.append(openButton, deleteButton);
            conversationList.appendChild(row);
        });
    } catch (error) {
        conversationList.innerHTML = "";
        const message = document.createElement("p");
        message.className = "empty-history";
        message.textContent = error.message || "Unable to load saved conversations.";
        conversationList.appendChild(message);
    }
}

async function openConversation(conversationId) {
    try {
        const response = await fetch(`/conversations/${conversationId}`);
        const conversation = await response.json();
        if (!response.ok) throw new Error(conversation.error || "Could not open this conversation.");

        activeConversationId = conversation.id;
        chatBox.innerHTML = "";
        if (conversation.messages.length === 0) showWelcome();
        conversation.messages.forEach(message => {
            addMessage(message.message, message.role === "user" ? "user" : "bot", message.created_at);
        });
        appShell.classList.remove("show-sidebar");
        await loadHistory();
    } catch (error) {
        addMessage(error.message || "Unable to open this conversation.", "bot", null, "error");
    }
}

function startNewConversation() {
    activeConversationId = null;
    showWelcome();
    conversationList.querySelectorAll(".conversation-item").forEach(item => item.classList.remove("active"));
    appShell.classList.remove("show-sidebar");
    userInput.focus();
}

async function deleteConversation(conversationId) {
    if (!window.confirm("Delete this chat history?")) return;

    try {
        const response = await fetch(`/conversations/${conversationId}`, { method: "DELETE" });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Could not delete this chat.");

        if (activeConversationId === conversationId) {
            activeConversationId = null;
            showWelcome();
        }
        await loadHistory();
    } catch (error) {
        addMessage(error.message || "Could not delete this chat.", "bot", null, "error");
    }
}

async function clearHistory() {
    if (!window.confirm("Delete all chat history?")) return;

    try {
        const response = await fetch("/conversations", { method: "DELETE" });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Could not clear chat history.");

        activeConversationId = null;
        showWelcome();
        await loadHistory();
    } catch (error) {
        addMessage(error.message || "Could not clear chat history.", "bot", null, "error");
    }
}

async function sendMessage(event) {
    event.preventDefault();
    const query = userInput.value.trim();
    if (!query || sendBtn.disabled) return;

    const now = new Date().toISOString();
    userInput.value = "";
    sendBtn.disabled = true;
    addMessage(query, "user", now);
    const loading = addMessage("Thinking…", "bot", null, "typing");

    try {
        const payload = {
            query
        };
        if (activeConversationId !== null) payload.conversation_id = activeConversationId;

        const response = await fetch("/generate-riddle", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const result = await response.json();
        loading.remove();
        if (result.conversation_id !== undefined) activeConversationId = result.conversation_id;

        if (!response.ok || !result.success) {
            addMessage(result.error || "The riddle could not be generated. Please try again.", "bot", null, "error");
        } else {
            addMessage(result.riddle, "bot", result.created_at);
        }
    } catch (error) {
        loading.remove();
        addMessage("Unable to reach the chatbot server. Check that Flask and Ollama are running, then try again.", "bot", null, "error");
    } finally {
        sendBtn.disabled = false;
        userInput.focus();
        await loadHistory();
    }
}

messageForm.addEventListener("submit", sendMessage);
chatbotLauncher.addEventListener("click", () => {
    appShell.classList.remove("show-sidebar");
    userInput.focus();
});
document.getElementById("new-chat-btn").addEventListener("click", startNewConversation);
document.getElementById("clear-history-btn").addEventListener("click", clearHistory);
document.getElementById("back-btn").addEventListener("click", () => {
    appShell.classList.add("show-sidebar");
});

showWelcome();
loadHistory();
