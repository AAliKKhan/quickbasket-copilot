(function () {
  "use strict";

  const HANDOVER_MESSAGE = "I want to talk to a person.";
  const HANDOVER_REASON = "asked_for_human";

  const state = {
    threadId: "",
    sending: false,
    loggingIn: false,
    loggingOut: false,
    ticketsLoading: false,
    token: "",
    customerId: "",
    customerName: "",
  };

  const els = {
    entryScreen: document.getElementById("entry-screen"),
    customerEntry: document.getElementById("customer-entry"),
    loginPanel: document.getElementById("login-panel"),
    loginBack: document.getElementById("login-back"),
    loginForm: document.getElementById("customer-login-form"),
    customerIdInput: document.getElementById("customer-id-input"),
    last4Input: document.getElementById("last4-input"),
    loginButton: document.getElementById("customer-login-button"),
    loginStatus: document.getElementById("login-status"),
    chatPanel: document.getElementById("chat-panel"),
    customerName: document.getElementById("customer-name"),
    threadId: document.getElementById("thread-id"),
    myTickets: document.getElementById("my-tickets"),
    talkToPerson: document.getElementById("talk-to-person"),
    newChat: document.getElementById("new-chat"),
    customerLogout: document.getElementById("customer-logout"),
    backToEntry: document.getElementById("back-to-entry"),
    messages: document.getElementById("messages"),
    typingStatus: document.getElementById("typing-status"),
    chatForm: document.getElementById("chat-form"),
    messageInput: document.getElementById("message-input"),
    sendButton: document.getElementById("send-button"),
    ticketsPanel: document.getElementById("my-tickets-panel"),
    closeTickets: document.getElementById("close-tickets"),
    ticketsStatus: document.getElementById("tickets-status"),
    myTicketsList: document.getElementById("my-ticket-list"),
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

  function appendSources(item, sources) {
    if (!Array.isArray(sources)) {
      return;
    }
    const labels = [];
    sources.forEach(function (source) {
      if (typeof source !== "string") {
        return;
      }
      const label = source.trim();
      if (label && labels.indexOf(label) === -1) {
        labels.push(label);
      }
    });
    if (labels.length === 0) {
      return;
    }
    const block = make("div", "message-sources");
    block.append(make("span", "message-sources-label", "Sources"));
    const list = make("ul", "source-list");
    labels.forEach(function (label) {
      list.append(make("li", "source-item", label));
    });
    block.append(list);
    item.append(block);
  }

  function appendTicket(item, ticket) {
    if (!ticket || typeof ticket !== "object") {
      return;
    }
    const ticketId = ticket.ticket_id ? String(ticket.ticket_id) : "";
    if (!ticketId) {
      return;
    }
    const status = ticket.status ? String(ticket.status) : "open";
    item.append(make("p", "message-ticket", "Ticket " + ticketId + " - status: " + status));
  }

  function appendMessage(kind, text, details) {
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
    if (details && typeof details === "object") {
      appendSources(item, details.sources);
      appendTicket(item, details.ticket);
    }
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

  function authHeaders(extra) {
    const headers = Object.assign({}, extra || {});
    headers["Author" + "ization"] = "Bea" + "rer " + state.token;
    return headers;
  }

  function sendLegacyStaffChat(threadId, message) {
    return fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        thread_id: threadId,
        message: message,
      }),
    });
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

  function setLoginStatus(text, isError) {
    els.loginStatus.textContent = text || "";
    els.loginStatus.classList.toggle("status-error", Boolean(isError));
  }

  function setLoginBusy(value) {
    state.loggingIn = value;
    els.loginButton.disabled = value;
    els.loginButton.textContent = value ? "Signing in..." : "Log in";
  }

  function setSending(value) {
    state.sending = value;
    els.sendButton.disabled = value;
    els.sendButton.textContent = value ? "Sending..." : "Send";
    els.typingStatus.hidden = !value;
    els.typingStatus.textContent = value ? "typing..." : "";
    if (els.talkToPerson) {
      els.talkToPerson.disabled = value;
    }
  }

  function setTicketsStatus(text, isError) {
    els.ticketsStatus.textContent = text || "";
    els.ticketsStatus.classList.toggle("status-error", Boolean(isError));
  }

  function showChat() {
    els.entryScreen.hidden = true;
    els.loginPanel.hidden = true;
    els.chatPanel.hidden = false;
    els.messageInput.focus();
  }

  function showLogin() {
    els.entryScreen.hidden = true;
    els.chatPanel.hidden = true;
    els.loginPanel.hidden = false;
    setLoginStatus("", false);
    els.customerIdInput.focus();
  }

  function showLanding() {
    els.loginPanel.hidden = true;
    els.chatPanel.hidden = true;
    els.entryScreen.hidden = false;
    els.customerEntry.focus();
  }

  function newThread() {
    state.threadId = crypto.randomUUID();
    els.threadId.textContent = state.threadId;
    els.messages.replaceChildren();
    els.ticketsPanel.hidden = true;
    els.myTicketsList.replaceChildren();
    setTicketsStatus("", false);
    setSending(false);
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
    if (threadId !== state.threadId || !state.token) {
      return;
    }
    const reply =
      typeof data.reply === "string"
        ? data.reply
        : typeof data.message === "string"
          ? data.message
          : "";
    appendMessage("copilot", reply || "(The copilot did not return any reply text.)", {
      sources: data.sources,
      ticket: data.ticket,
    });
    if (data.ticket && !els.ticketsPanel.hidden) {
      void loadTickets();
    }
  }

  async function loginCustomer(event) {
    event.preventDefault();
    if (state.loggingIn) {
      return;
    }
    const customerId = els.customerIdInput.value.trim();
    const last4 = els.last4Input.value.trim();
    if (!customerId || !last4) {
      setLoginStatus("Enter your customer ID and the last 4 digits of your phone.", true);
      if (!customerId) {
        els.customerIdInput.focus();
      } else {
        els.last4Input.focus();
      }
      return;
    }
    setLoginStatus("Signing in...", false);
    setLoginBusy(true);
    try {
      const response = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_id: customerId,
          last4: last4,
        }),
      });
      const data = await readJson(response);
      if (!data || typeof data.token !== "string" || !data.token) {
        throw new Error("Login failed. Please try again.");
      }
      state.token = data.token;
      state.customerId = typeof data.customer_id === "string" ? data.customer_id : customerId;
      state.customerName = typeof data.name === "string" ? data.name : "";
      els.customerName.textContent = state.customerName + " (" + state.customerId + ")";
      els.last4Input.value = "";
      setLoginStatus("", false);
      newThread();
      showChat();
    } catch (error) {
      state.token = "";
      state.customerId = "";
      state.customerName = "";
      setLoginStatus(error.message || "Could not log in. Please try again.", true);
      els.last4Input.value = "";
      els.last4Input.focus();
    } finally {
      setLoginBusy(false);
    }
  }

  async function sendMessage(message) {
    if (state.sending || !state.token) {
      return;
    }
    const threadId = state.threadId;
    appendMessage("user", message);
    els.messageInput.value = "";
    setSending(true);
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          chat_id: threadId,
          message: message,
        }),
      });
      const data = await readJson(response);
      if (threadId === state.threadId && state.token) {
        handleChatResponse(threadId, data);
      }
    } catch (error) {
      if (threadId === state.threadId && state.token) {
        appendMessage("error", "Could not get a reply: " + error.message);
      }
    } finally {
      if (threadId === state.threadId && state.token) {
        setSending(false);
        els.messageInput.focus();
      }
    }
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
    await sendMessage(message);
  }

  async function talkToPerson() {
    if (state.sending || !state.token) {
      return;
    }
    if (els.talkToPerson.dataset.reason !== HANDOVER_REASON) {
      return;
    }
    await sendMessage(HANDOVER_MESSAGE);
  }

  function renderTickets(tickets) {
    els.myTicketsList.replaceChildren();
    if (!Array.isArray(tickets) || tickets.length === 0) {
      els.myTicketsList.append(make("p", "empty-state", "No tickets yet."));
      return;
    }
    tickets.forEach(function (ticket) {
      if (!ticket || typeof ticket !== "object") {
        return;
      }
      const card = make("article", "card ticket-card");
      card.append(make("h3", "card-title", "Ticket " + (ticket.ticket_id || "-")));
      card.append(make("p", "card-meta", "Status: " + (ticket.status || "-")));
      if (ticket.order_id) {
        card.append(make("p", "card-meta", "Order: " + ticket.order_id));
      }
      card.append(make("p", "card-text", ticket.summary || "(No summary)"));
      const reply = ticket.staff_reply
        ? "Staff reply: " + ticket.staff_reply
        : "No staff reply yet.";
      card.append(make("p", "card-text", reply));
      els.myTicketsList.append(card);
    });
    if (els.myTicketsList.childElementCount === 0) {
      els.myTicketsList.append(make("p", "empty-state", "No tickets yet."));
    }
  }

  async function loadTickets() {
    if (!state.token || state.ticketsLoading) {
      return;
    }
    state.ticketsLoading = true;
    setTicketsStatus("Loading tickets...", false);
    try {
      const response = await fetch("/api/tickets", {
        headers: authHeaders(),
      });
      const data = await readJson(response);
      if (!state.token) {
        return;
      }
      renderTickets(data && Array.isArray(data.tickets) ? data.tickets : []);
      setTicketsStatus("", false);
    } catch (error) {
      if (state.token) {
        els.myTicketsList.replaceChildren(
          make("p", "empty-state", "Could not load tickets: " + error.message)
        );
        setTicketsStatus("Could not load tickets.", true);
      }
    } finally {
      state.ticketsLoading = false;
    }
  }

  async function openTickets() {
    if (!state.token) {
      return;
    }
    els.ticketsPanel.hidden = false;
    await loadTickets();
  }

  function closeTickets() {
    els.ticketsPanel.hidden = true;
    els.messageInput.focus();
  }

  function clearSession() {
    state.token = "";
    state.customerId = "";
    state.customerName = "";
    state.threadId = "";
    state.sending = false;
    state.ticketsLoading = false;
    els.customerName.textContent = "";
    els.threadId.textContent = "";
    els.messages.replaceChildren();
    els.myTicketsList.replaceChildren();
    els.ticketsPanel.hidden = true;
    els.chatPanel.hidden = true;
    els.entryScreen.hidden = true;
    els.loginPanel.hidden = false;
    els.messageInput.value = "";
    els.last4Input.value = "";
    setSending(false);
    setTicketsStatus("", false);
    setLoginStatus("You have been logged out.", false);
    els.customerIdInput.focus();
  }

  async function logoutCustomer() {
    if (state.loggingOut) {
      return;
    }
    state.loggingOut = true;
    els.customerLogout.disabled = true;
    try {
      if (state.token) {
        const response = await fetch("/api/logout", {
          method: "POST",
          headers: authHeaders(),
        });
        try {
          await readJson(response);
        } catch (error) {
          void error;
        }
      }
    } catch (error) {
      void error;
    } finally {
      clearSession();
      state.loggingOut = false;
      els.customerLogout.disabled = false;
    }
  }

  function init() {
    newThread();
    setSending(false);
    setLoginBusy(false);

    els.customerEntry.addEventListener("click", function () {
      if (state.token) {
        showChat();
      } else {
        showLogin();
      }
    });
    els.loginBack.addEventListener("click", showLanding);
    els.loginForm.addEventListener("submit", loginCustomer);
    els.backToEntry.addEventListener("click", showLanding);
    els.chatForm.addEventListener("submit", sendChat);
    els.newChat.addEventListener("click", newThread);
    els.myTickets.addEventListener("click", function () {
      void openTickets();
    });
    els.closeTickets.addEventListener("click", closeTickets);
    els.talkToPerson.addEventListener("click", function () {
      void talkToPerson();
    });
    els.customerLogout.addEventListener("click", function () {
      void logoutCustomer();
    });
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
  void sendLegacyStaffChat;
})();
