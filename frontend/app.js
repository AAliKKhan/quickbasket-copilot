(function () {
  "use strict";

  const HANDOVER_MESSAGE = "I want to talk to a person.";
  const HANDOVER_REASON = "asked_for_human";
  const REVEAL_INTERVAL_MS = 24;
  const REVEAL_CHARS_PER_TICK = 4;

  const state = {
    threadId: "",
    sending: false,
    loggingIn: false,
    loggingOut: false,
    ticketsLoading: false,
    token: "",
    customerId: "",
    customerName: "",
    streamController: null,
    streamThreadId: "",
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
    typingLabel: document.getElementById("typing-label"),
    typingDots: document.querySelector(".typing-dots"),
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

  function updateAssistantBubble(item, text) {
    if (!item) {
      return;
    }
    const body = item.querySelector(".message-text");
    if (!body) {
      return;
    }
    body.textContent = String(text);
    els.messages.scrollTop = els.messages.scrollHeight;
  }

  function renderStreamDetails(item, details) {
    if (!item || !details || typeof details !== "object") {
      return;
    }
    appendSources(item, details.sources);
    appendTicket(item, details.ticket);
    els.messages.scrollTop = els.messages.scrollHeight;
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

  function isSignedIn() {
    return Boolean(state.token || state.customerId);
  }

  function authHeaders(extra) {
    const headers = Object.assign({}, extra || {});
    if (state.token) {
      headers["Author" + "ization"] = "Bea" + "rer " + state.token;
    }
    return headers;
  }

  function parseSseEvent(block) {
    const lines = String(block).split(/\r?\n/);
    let eventName = "message";
    const dataLines = [];
    lines.forEach(function (line) {
      if (!line || line.indexOf(":") === 0) {
        return;
      }
      const separator = line.indexOf(":");
      const field = separator === -1 ? line : line.slice(0, separator);
      let value = separator === -1 ? "" : line.slice(separator + 1);
      if (value.indexOf(" ") === 0) {
        value = value.slice(1);
      }
      if (field === "event") {
        eventName = value || "message";
      } else if (field === "data") {
        dataLines.push(value);
      }
    });
    if (dataLines.length === 0) {
      return null;
    }
    try {
      return {
        event: eventName,
        data: JSON.parse(dataLines.join("\n")),
      };
    } catch (error) {
      return null;
    }
  }

  async function consumeChatStream(response, onEvent) {
    if (!response.body || typeof response.body.getReader !== "function") {
      throw new Error("Streaming is not supported by this browser.");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    function processBlock(block) {
      const parsed = parseSseEvent(block);
      if (parsed) {
        onEvent(parsed.event, parsed.data);
      }
    }
    try {
      while (true) {
        const read = await reader.read();
        if (read.done) {
          break;
        }
        buffer += decoder.decode(read.value, { stream: true });
        let boundary = buffer.indexOf("\n\n");
        while (boundary !== -1) {
          processBlock(buffer.slice(0, boundary));
          buffer = buffer.slice(boundary + 2);
          boundary = buffer.indexOf("\n\n");
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) {
        processBlock(buffer);
      }
    } finally {
      reader.releaseLock();
    }
  }

  function abortStream() {
    const controller = state.streamController;
    state.streamController = null;
    state.streamThreadId = "";
    if (controller) {
      try {
        controller.abort();
      } catch (error) {
        void error;
      }
    }
  }

  async function sendJsonChat(threadId, message) {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        chat_id: threadId,
        message: message,
      }),
    });
    const data = await readJson(response);
    if (threadId === state.threadId && isSignedIn()) {
      handleChatResponse(threadId, data);
    }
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

  function showTypingStatus() {
    if (!els.typingStatus) {
      return;
    }
    els.typingStatus.hidden = false;
    if (els.typingLabel) {
      els.typingLabel.textContent = "typing...";
    }
    if (els.typingDots) {
      els.typingDots.hidden = false;
    }
  }

  function hideTypingStatus() {
    if (!els.typingStatus) {
      return;
    }
    els.typingStatus.hidden = true;
    if (els.typingLabel) {
      els.typingLabel.textContent = "";
    }
    if (els.typingDots) {
      els.typingDots.hidden = true;
    }
  }

  function setSending(value) {
    state.sending = value;
    els.sendButton.disabled = value;
    els.sendButton.textContent = value ? "Sending..." : "Send";
    if (value) {
      showTypingStatus();
    } else {
      hideTypingStatus();
    }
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
    abortStream();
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

  async function restoreLatestConversation() {
    if (!isSignedIn()) {
      return false;
    }
    const token = state.token;
    try {
      const response = await fetch("/api/conversations/latest", {
        headers: authHeaders(),
      });
      const data = await readJson(response);
      if (token !== state.token || !isSignedIn()) {
        return false;
      }
      const chatId = data && typeof data.chat_id === "string" ? data.chat_id : "";
      const messages =
        data && Array.isArray(data.messages) ? data.messages : [];
      const validMessages = messages.filter(function (message) {
        return (
          message &&
          typeof message === "object" &&
          typeof message.text === "string" &&
          (message.role === "user" || message.role === "assistant")
        );
      });
      if (!chatId || validMessages.length === 0) {
        return false;
      }
      abortStream();
      state.threadId = data.chat_id;
      els.threadId.textContent = state.threadId;
      els.messages.replaceChildren();
      validMessages.forEach(function (message) {
        if (message.role === "user") {
          appendMessage("user", message.text);
          return;
        }
        appendMessage("copilot", message.text, {
          sources: Array.isArray(message.sources) ? message.sources : [],
          ticket:
            message.ticket && typeof message.ticket === "object"
              ? message.ticket
              : null,
        });
      });
      return true;
    } catch (error) {
      if (token === state.token && isSignedIn()) {
        appendMessage(
          "error",
          "Could not load your previous conversation. You can keep chatting here."
        );
      }
      return false;
    }
  }

  async function restoreSession() {
    if (isSignedIn()) {
      return true;
    }
    try {
      const response = await fetch("/api/session");
      if (response.status === 401) {
        return false;
      }
      const data = await readJson(response);
      const customerId =
        data && typeof data.customer_id === "string" ? data.customer_id : "";
      const customerName = data && typeof data.name === "string" ? data.name : "";
      if (!customerId) {
        return false;
      }
      state.customerId = customerId;
      state.customerName = customerName;
      els.customerName.textContent = customerName + " (" + customerId + ")";
      newThread();
      await restoreLatestConversation();
      showChat();
      return true;
    } catch (error) {
      return false;
    }
  }

  function fillPrompt(text) {
    if (!text) {
      return;
    }
    els.messageInput.value = String(text);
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
    if (threadId !== state.threadId || !isSignedIn()) {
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
      await restoreLatestConversation();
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
    if (state.sending || !isSignedIn()) {
      return;
    }
    const threadId = state.threadId;
    appendMessage("user", message);
    els.messageInput.value = "";
    setSending(true);
    const controller =
      typeof AbortController === "function" ? new AbortController() : null;
    state.streamController = controller;
    state.streamThreadId = threadId;
    let assistantItem = null;
    let accumulated = "";
    let finished = false;
    let revealedChars = 0;
    let revealTimer = null;
    let pendingDone = null;
    let revealWaiter = null;

    function ensureAssistantBubble() {
      if (!assistantItem) {
        assistantItem = appendMessage("copilot", "");
      }
      return assistantItem;
    }

    function isCurrentStream() {
      if (threadId !== state.threadId) {
        return false;
      }
      return isSignedIn();
    }

    function resolveRevealWaiter() {
      const waiter = revealWaiter;
      revealWaiter = null;
      if (waiter) {
        waiter();
      }
    }

    function stopRevealTimer() {
      if (revealTimer !== null) {
        clearTimeout(revealTimer);
        revealTimer = null;
      }
    }

    function cancelReveal() {
      stopRevealTimer();
      pendingDone = null;
      resolveRevealWaiter();
    }

    function applyPendingDone() {
      const data = pendingDone;
      pendingDone = null;
      stopRevealTimer();
      if (!data || !isCurrentStream()) {
        resolveRevealWaiter();
        return;
      }
      if (data.status === "pending_approval") {
        if (assistantItem) {
          assistantItem.remove();
        }
        handleChatResponse(threadId, data);
        resolveRevealWaiter();
        return;
      }
      const bubble = ensureAssistantBubble();
      const reply =
        typeof data.reply === "string" && data.reply
          ? data.reply
          : accumulated || "(The copilot did not return any reply text.)";
      updateAssistantBubble(bubble, reply);
      renderStreamDetails(bubble, {
        sources: data.sources,
        ticket: data.ticket,
      });
      if (data.ticket && !els.ticketsPanel.hidden) {
        void loadTickets();
      }
      resolveRevealWaiter();
    }

    function scheduleReveal() {
      if (!isCurrentStream()) {
        cancelReveal();
        return;
      }
      if (revealTimer !== null) {
        return;
      }
      if (revealedChars >= accumulated.length) {
        if (pendingDone) {
          applyPendingDone();
        } else {
          resolveRevealWaiter();
        }
        return;
      }
      revealTimer = setTimeout(function () {
        revealTimer = null;
        if (!isCurrentStream()) {
          cancelReveal();
          return;
        }
        revealedChars = Math.min(
          accumulated.length,
          revealedChars + REVEAL_CHARS_PER_TICK
        );
        updateAssistantBubble(
          ensureAssistantBubble(),
          accumulated.slice(0, revealedChars)
        );
        if (revealedChars >= accumulated.length) {
          if (pendingDone) {
            applyPendingDone();
          } else {
            resolveRevealWaiter();
          }
          return;
        }
        scheduleReveal();
      }, REVEAL_INTERVAL_MS);
    }

    function waitForReveal() {
      if (!pendingDone && revealedChars >= accumulated.length) {
        return Promise.resolve();
      }
      return new Promise(function (resolve) {
        revealWaiter = resolve;
        scheduleReveal();
      });
    }

    function handleStreamEvent(eventName, data) {
      if (!isCurrentStream()) {
        return;
      }
      if (eventName === "delta" && data && typeof data.text === "string") {
        const firstDelta = accumulated.length === 0 && data.text.length > 0;
        accumulated += data.text;
        if (firstDelta) {
          hideTypingStatus();
          revealedChars = Math.min(
            accumulated.length,
            REVEAL_CHARS_PER_TICK
          );
          updateAssistantBubble(
            ensureAssistantBubble(),
            accumulated.slice(0, revealedChars)
          );
          if (revealedChars < accumulated.length) {
            scheduleReveal();
          }
        } else if (data.text.length > 0) {
          scheduleReveal();
        }
        return;
      }
      if (eventName === "done" && data && typeof data === "object") {
        finished = true;
        pendingDone = data;
        scheduleReveal();
        return;
      }
      if (eventName === "error") {
        const detail =
          data && typeof data.detail === "string"
            ? data.detail
            : "The reply stream failed. Please try again.";
        throw new Error(detail);
      }
    }

    try {
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: authHeaders({
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        }),
        body: JSON.stringify({
          chat_id: threadId,
          message: message,
        }),
        signal: controller ? controller.signal : undefined,
      });
      if (response.status === 404 || response.status === 405) {
        await sendJsonChat(threadId, message);
        finished = true;
        return;
      }
      if (!response.ok) {
        await readJson(response);
        return;
      }
      const contentType =
        response.headers && typeof response.headers.get === "function"
          ? response.headers.get("content-type") || ""
          : "";
      if (contentType.toLowerCase().indexOf("text/event-stream") === -1) {
        const data = await readJson(response);
        if (isCurrentStream()) {
          handleChatResponse(threadId, data);
        }
        finished = true;
        return;
      }
      await consumeChatStream(response, handleStreamEvent);
      if (!finished) {
        throw new Error("The reply stream ended before the answer finished.");
      }
      await waitForReveal();
    } catch (error) {
      if (error && error.name === "AbortError") {
        cancelReveal();
        return;
      }
      cancelReveal();
      if (isCurrentStream()) {
        appendMessage(
          "error",
          "Could not get a reply: " +
            (error && error.message ? error.message : "Please try again.")
        );
      }
    } finally {
      cancelReveal();
      if (state.streamController === controller) {
        state.streamController = null;
        state.streamThreadId = "";
      }
      if (threadId === state.threadId && isSignedIn()) {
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
    if (state.sending || !isSignedIn()) {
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
    if (!isSignedIn() || state.ticketsLoading) {
      return;
    }
    state.ticketsLoading = true;
    setTicketsStatus("Loading tickets...", false);
    try {
      const response = await fetch("/api/tickets", {
        headers: authHeaders(),
      });
      const data = await readJson(response);
      if (!isSignedIn()) {
        return;
      }
      renderTickets(data && Array.isArray(data.tickets) ? data.tickets : []);
      setTicketsStatus("", false);
    } catch (error) {
      if (isSignedIn()) {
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
    if (!isSignedIn()) {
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
    abortStream();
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
      if (isSignedIn()) {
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
      if (isSignedIn()) {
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
    document.querySelectorAll("[data-prompt]").forEach(function (button) {
      if (button.id === "talk-to-person") {
        return;
      }
      button.addEventListener("click", function () {
        fillPrompt(button.dataset.prompt || "");
      });
    });
    void restoreSession();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
  void sendLegacyStaffChat;
})();
