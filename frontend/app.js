(function () {
  "use strict";

  const state = {
    threadId: "",
    sending: false,
  };

  const els = {
    entryScreen: document.getElementById("entry-screen"),
    customerEntry: document.getElementById("customer-entry"),
    backToEntry: document.getElementById("back-to-entry"),
    chatPanel: document.getElementById("chat-panel"),
    threadId: document.getElementById("thread-id"),
    newChat: document.getElementById("new-chat"),
    messages: document.getElementById("messages"),
    chatForm: document.getElementById("chat-form"),
    messageInput: document.getElementById("message-input"),
    sendButton: document.getElementById("send-button"),
  };

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function appendMessage(kind, text) {
    const labels = {
      user: "You",
      copilot: "Copilot",
      pending: "Needs staff",
      error: "Error",
    };
    const item = make("article", "message message-" + kind);
    item.append(make("span", "message-role", labels[kind] || "Copilot"));
    const body = make("p", "message-text");
    body.textContent = String(text);
    item.append(body);
    els.messages.append(item);
    els.messages.scrollTop = els.messages.scrollHeight;
    return item;
  }

  async function readJson(response) {
    let body = null;
    try {
      body = await response.json();
    } catch (error) {
      body = null;
    }
    if (!response.ok) {
      const detail =
        body && typeof body.detail === "string"
          ? body.detail
          : "Request failed (" + response.status + ").";
      throw new Error(detail);
    }
    return body;
  }

  function describePending(pending) {
    const args = pending && typeof pending.args === "object" && pending.args ? pending.args : {};
    return {
      order: pending && pending.order_id !== undefined ? pending.order_id : args.order_id || "-",
      sku: pending && pending.sku !== undefined ? pending.sku : args.sku || "-",
      reason: pending && pending.reason !== undefined ? pending.reason : args.reason || "-",
      amount: pending && pending.amount !== undefined ? pending.amount : "-",
    };
  }

  function pendingFromResponse(data) {
    if (!data || typeof data !== "object") {
      return [];
    }
    if (Array.isArray(data.pending_refunds) && data.pending_refunds.length > 0) {
      return data.pending_refunds;
    }
    if (data.pending_refund && typeof data.pending_refund === "object") {
      return [data.pending_refund];
    }
    if (data.pending && typeof data.pending === "object") {
      return [data.pending];
    }
    return [];
  }

  function pendingNoticeText(pendingList, threadId) {
    return pendingList
      .map(function (pending) {
        const details = describePending(pending);
        return (
          "Refund waiting for staff approval (chat " +
          threadId +
          "): order " +
          details.order +
          ", item " +
          details.sku +
          ", reason " +
          details.reason +
          ", amount " +
          details.amount +
          ". A QuickBasket staff member will review it."
        );
      })
      .join("\n");
  }

  function setSending(value) {
    state.sending = value;
    els.sendButton.disabled = value;
    els.sendButton.textContent = value ? "Sending..." : "Send";
  }

  function newThread() {
    state.threadId = crypto.randomUUID();
    els.threadId.textContent = state.threadId;
    els.messages.replaceChildren();
    appendMessage(
      "copilot",
      "Hi! I can help with orders, products, policies, refunds and tickets. How can I help?"
    );
    els.messageInput.focus();
  }

  function handleChatResponse(threadId, data) {
    if (!data || typeof data !== "object") {
      appendMessage("error", "The copilot sent an unexpected reply. Please try again.");
      return;
    }
    if (data.status === "pending_approval") {
      const pending = pendingFromResponse(data);
      const notice =
        pending.length > 0
          ? pendingNoticeText(pending, threadId)
          : "A refund is waiting for QuickBasket staff review (chat " + threadId + ").";
      appendMessage("pending", notice);
      return;
    }
    if (threadId !== state.threadId) {
      return;
    }
    const reply =
      typeof data.reply === "string"
        ? data.reply
        : typeof data.message === "string"
          ? data.message
          : "";
    appendMessage("copilot", reply || "(The copilot did not return any reply text.)");
  }

  async function sendChat(event) {
    event.preventDefault();
    if (state.sending) {
      return;
    }
    const message = els.messageInput.value.trim();
    if (!message) {
      appendMessage("error", "Please type a message first.");
      return;
    }
    const threadId = state.threadId;
    appendMessage("user", message);
    els.messageInput.value = "";
    setSending(true);
    try {
      const response = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          thread_id: threadId,
          message: message,
        }),
      });
      const data = await readJson(response);
      handleChatResponse(threadId, data);
    } catch (error) {
      appendMessage("error", "Could not get a reply: " + error.message);
    } finally {
      setSending(false);
      els.messageInput.focus();
    }
  }

  function showChat() {
    els.entryScreen.hidden = true;
    els.chatPanel.hidden = false;
    els.messageInput.focus();
  }

  function showLanding() {
    els.chatPanel.hidden = true;
    els.entryScreen.hidden = false;
    els.customerEntry.focus();
  }

  function init() {
    newThread();
    setSending(false);

    els.customerEntry.addEventListener("click", showChat);
    els.backToEntry.addEventListener("click", showLanding);
    els.chatForm.addEventListener("submit", sendChat);
    els.newChat.addEventListener("click", newThread);
    els.messageInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        els.chatForm.requestSubmit();
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
