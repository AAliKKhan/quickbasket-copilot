(function () {
  "use strict";

  const SUMMARY_LABELS = [
    ["messages_in", "Messages in"],
    ["messages_out", "Messages out"],
    ["tool_calls", "Tool calls"],
    ["tool_errors", "Tool errors"],
    ["blocked", "Blocked"],
    ["refunds_approved", "Refunds approved"],
    ["refunds_rejected", "Refunds rejected"],
    ["errors", "Errors"],
  ];

  const state = {
    threadId: "",
    sending: false,
    pendingByThread: new Map(),
    tickets: [],
    refunds: [],
    summary: null,
    staffBusyThreads: new Set(),
    staffLoading: false,
  };

  const els = {
    chatTab: document.getElementById("chat-tab"),
    staffTab: document.getElementById("staff-tab"),
    chatPanel: document.getElementById("chat-panel"),
    staffPanel: document.getElementById("staff-panel"),
    threadId: document.getElementById("thread-id"),
    newChat: document.getElementById("new-chat"),
    messages: document.getElementById("messages"),
    chatForm: document.getElementById("chat-form"),
    messageInput: document.getElementById("message-input"),
    sendButton: document.getElementById("send-button"),
    staffStatus: document.getElementById("staff-status"),
    refreshStaff: document.getElementById("refresh-staff"),
    pendingRefunds: document.getElementById("pending-refunds"),
    ticketsList: document.getElementById("tickets-list"),
    refundsList: document.getElementById("refunds-list"),
    logsSummary: document.getElementById("logs-summary"),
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
      tool: pending && (pending.name || pending.tool) ? pending.name || pending.tool : "issue_refund",
      description: pending && pending.description ? pending.description : "",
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
          ". Open the Staff panel to approve or reject."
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
      if (pending.length > 0) {
        state.pendingByThread.set(threadId, pending);
      } else {
        state.pendingByThread.delete(threadId);
      }
      renderPendingRefunds();
      appendMessage(
        "pending",
        pending.length > 0
          ? pendingNoticeText(pending, threadId)
          : "A refund is waiting for staff approval in this chat."
      );
      return;
    }
    if (threadId !== state.threadId) {
      return;
    }
    state.pendingByThread.delete(threadId);
    renderPendingRefunds();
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

  function appendDetail(list, label, value) {
    const row = make("div", "detail-row");
    row.append(make("dt", "", label));
    row.append(make("dd", "", value));
    list.append(row);
  }

  function buildPendingCard(threadId, pending, index) {
    const details = describePending(pending);
    const card = make("article", "card pending-card");
    const heading = make("h3", "card-title");
    heading.textContent = "Order " + details.order + " - " + details.sku;
    card.append(heading);

    const list = make("dl", "detail-list");
    appendDetail(list, "Order", details.order);
    appendDetail(list, "SKU", details.sku);
    appendDetail(list, "Reason", details.reason);
    appendDetail(list, "Amount", details.amount);
    appendDetail(list, "Thread", threadId);
    appendDetail(list, "Tool", details.tool);
    card.append(list);

    if (details.description) {
      card.append(make("p", "card-note", details.description));
    }

    const reasonId = "reject-reason-" + threadId + "-" + index;
    const reasonLabel = make("label", "reason-field", "Reason for rejection");
    reasonLabel.htmlFor = reasonId;
    const reasonInput = make("input", "reason-input");
    reasonInput.type = "text";
    reasonInput.id = reasonId;
    reasonInput.placeholder = "Reason if rejecting (for example: not eligible)";
    reasonInput.maxLength = 500;
    reasonLabel.append(reasonInput);
    card.append(reasonLabel);

    const actions = make("div", "card-actions");
    const busy = state.staffBusyThreads.has(threadId);
    const approveButton = make("button", "button button-approve", "Approve");
    approveButton.type = "button";
    approveButton.disabled = busy;
    approveButton.addEventListener("click", function () {
      reasonInput.value = "";
      void decideRefund(threadId, "approve", "");
    });
    const rejectButton = make("button", "button button-reject", "Reject");
    rejectButton.type = "button";
    rejectButton.disabled = busy;
    rejectButton.addEventListener("click", function () {
      void decideRefund(threadId, "reject", reasonInput.value.trim());
    });
    actions.append(approveButton, rejectButton);
    card.append(actions);
    return card;
  }

  function renderPendingRefunds() {
    els.pendingRefunds.replaceChildren();
    let count = 0;
    state.pendingByThread.forEach(function (pendingList, threadId) {
      pendingList.forEach(function (pending, index) {
        if (!state.staffBusyThreads.has(threadId)) {
          count += 1;
        }
        els.pendingRefunds.append(buildPendingCard(threadId, pending, index));
      });
    });
    if (count === 0 && state.staffBusyThreads.size === 0) {
      els.pendingRefunds.append(
        make("p", "empty-state", "No refunds waiting for approval.")
      );
    }
  }

  function applyDecisionResponse(threadId, data) {
    if (data && data.status === "pending_approval") {
      const pending = pendingFromResponse(data);
      if (pending.length > 0) {
        state.pendingByThread.set(threadId, pending);
      } else {
        state.pendingByThread.delete(threadId);
      }
      if (threadId === state.threadId) {
        appendMessage(
          "pending",
          pending.length > 0
            ? pendingNoticeText(pending, threadId)
            : "Another refund is waiting for staff approval in this chat."
        );
      }
    } else {
      state.pendingByThread.delete(threadId);
      if (
        threadId === state.threadId &&
        data &&
        typeof data.reply === "string" &&
        data.reply
      ) {
        appendMessage("copilot", data.reply);
      }
    }
    renderPendingRefunds();
  }

  function setStaffStatus(text, isError) {
    els.staffStatus.textContent = text || "";
    els.staffStatus.classList.toggle("status-error", Boolean(isError));
  }

  async function decideRefund(threadId, decision, reason) {
    if (state.staffBusyThreads.has(threadId)) {
      return;
    }
    state.staffBusyThreads.add(threadId);
    renderPendingRefunds();
    setStaffStatus(
      decision === "approve" ? "Approving refund..." : "Rejecting refund...",
      false
    );
    try {
      const response = await fetch("/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          thread_id: threadId,
          decision: decision,
          reason: reason,
        }),
      });
      const data = await readJson(response);
      applyDecisionResponse(threadId, data);
      setStaffStatus(
        decision === "approve" ? "Refund approved." : "Refund rejected.",
        false
      );
    } catch (error) {
      setStaffStatus("Decision failed: " + error.message, true);
    } finally {
      state.staffBusyThreads.delete(threadId);
      renderPendingRefunds();
      await refreshStaff();
    }
  }

  function renderTickets() {
    els.ticketsList.replaceChildren();
    if (state.tickets.length === 0) {
      els.ticketsList.append(make("p", "empty-state", "No tickets yet."));
      return;
    }
    state.tickets.forEach(function (ticket) {
      const card = make("article", "card");
      const heading = make("h3", "card-title");
      heading.textContent = ticket.ticket_id || "Ticket";
      card.append(heading);
      const summary = make("p", "card-text");
      summary.textContent = ticket.summary || "(No summary)";
      card.append(summary);
      card.append(
        make(
          "p",
          "card-meta",
          "Category: " +
            (ticket.category || "-") +
            " | Priority: " +
            (ticket.priority || "-") +
            " | Order: " +
            (ticket.order_id || "None")
        )
      );
      els.ticketsList.append(card);
    });
  }

  function renderRefunds() {
    els.refundsList.replaceChildren();
    if (state.refunds.length === 0) {
      els.refundsList.append(make("p", "empty-state", "No refunds yet."));
      return;
    }
    state.refunds.forEach(function (refund) {
      const card = make("article", "card");
      const heading = make("h3", "card-title");
      heading.textContent = refund.refund_id || "Refund";
      card.append(heading);
      const amount = make("p", "card-text");
      amount.textContent = "Amount: " + (refund.amount !== undefined ? refund.amount : "-");
      card.append(amount);
      card.append(
        make(
          "p",
          "card-meta",
          "Order: " +
            (refund.order_id || "-") +
            " | SKU: " +
            (refund.sku || "-") +
            " | Reason: " +
            (refund.reason || "-")
        )
      );
      els.refundsList.append(card);
    });
  }

  function renderSummary() {
    els.logsSummary.replaceChildren();
    SUMMARY_LABELS.forEach(function (entry) {
      const key = entry[0];
      const label = entry[1];
      const value =
        state.summary && typeof state.summary[key] === "number"
          ? state.summary[key]
          : 0;
      const stat = make("div", "stat");
      stat.append(make("span", "stat-label", label));
      stat.append(make("strong", "stat-value", value));
      els.logsSummary.append(stat);
    });
  }

  async function refreshStaff() {
    if (state.staffLoading) {
      return;
    }
    state.staffLoading = true;
    try {
      const responses = await Promise.all([
        fetch("/tickets"),
        fetch("/refunds"),
        fetch("/logs/summary"),
      ]);
      const tickets = await readJson(responses[0]);
      const refunds = await readJson(responses[1]);
      const summary = await readJson(responses[2]);
      state.tickets = Array.isArray(tickets) ? tickets : [];
      state.refunds = Array.isArray(refunds) ? refunds : [];
      state.summary = summary && typeof summary === "object" ? summary : null;
      setStaffStatus("", false);
      renderTickets();
      renderRefunds();
      renderSummary();
    } catch (error) {
      setStaffStatus("Could not refresh staff data: " + error.message, true);
    } finally {
      state.staffLoading = false;
    }
  }

  function selectTab(name) {
    const isChat = name === "chat";
    els.chatTab.setAttribute("aria-selected", String(isChat));
    els.staffTab.setAttribute("aria-selected", String(!isChat));
    els.chatPanel.hidden = !isChat;
    els.staffPanel.hidden = isChat;
    if (isChat) {
      els.chatTab.focus();
    } else {
      els.staffTab.focus();
      void refreshStaff();
    }
  }

  function handleTabKeys(event) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") {
      return;
    }
    event.preventDefault();
    const goToStaff = document.activeElement === els.chatTab;
    selectTab(goToStaff ? "staff" : "chat");
  }

  function init() {
    newThread();
    setSending(false);
    renderPendingRefunds();
    renderTickets();
    renderRefunds();
    renderSummary();

    els.chatForm.addEventListener("submit", sendChat);
    els.newChat.addEventListener("click", newThread);
    els.chatTab.addEventListener("click", function () {
      selectTab("chat");
    });
    els.staffTab.addEventListener("click", function () {
      selectTab("staff");
    });
    els.chatTab.addEventListener("keydown", handleTabKeys);
    els.staffTab.addEventListener("keydown", handleTabKeys);
    els.refreshStaff.addEventListener("click", function () {
      void refreshStaff();
    });
    els.messageInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        els.chatForm.requestSubmit();
      }
    });

    void refreshStaff();
    setInterval(function () {
      void refreshStaff();
    }, 3000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
