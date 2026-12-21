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

  const TICKET_STATUS_LABELS = {
    open: "Open",
    in_progress: "In progress",
    waiting_on_customer: "Waiting on customer",
    resolved: "Resolved",
    closed: "Closed",
  };

  const state = {
    pendingByThread: new Map(),
    deskTickets: [],
    deskBusyTickets: new Set(),
    replyDrafts: new Map(),
    rejectDrafts: new Map(),
    tickets: [],
    refunds: [],
    summary: null,
    staffBusyThreads: new Set(),
    staffLoading: false,
    redirecting: false,
  };

  const els = {
    staffPanel: document.getElementById("staff-panel"),
    staffStatus: document.getElementById("staff-status"),
    staffUser: document.getElementById("staff-user"),
    logoutButton: document.getElementById("logout-button"),
    refreshStaff: document.getElementById("refresh-staff"),
    deskTicketsList: document.getElementById("customer-tickets-list"),
    pendingRefunds: document.getElementById("pending-refunds"),
    ticketsList: document.getElementById("tickets-list"),
    refundsList: document.getElementById("refunds-list"),
    logsSummary: document.getElementById("logs-summary"),
  };

  function redirectToLogin() {
    if (state.redirecting) {
      return;
    }
    state.redirecting = true;
    if (els.staffPanel) {
      els.staffPanel.hidden = true;
    }
    window.location.assign("/staff/login");
  }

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

  async function readJson(response) {
    if (response.status === 401) {
      redirectToLogin();
      throw new Error("Your session has expired. Please sign in again.");
    }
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
    state.pendingByThread.forEach(function (pendingList, threadId) {
      pendingList.forEach(function (pending, index) {
        els.pendingRefunds.append(buildPendingCard(threadId, pending, index));
      });
    });
    if (state.pendingByThread.size === 0) {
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
    } else {
      state.pendingByThread.delete(threadId);
    }
    renderPendingRefunds();
  }

  function setStaffStatus(text, isError) {
    els.staffStatus.textContent = text || "";
    els.staffStatus.classList.toggle("status-error", Boolean(isError));
  }

  async function loadStaffUser() {
    try {
      const response = await fetch("/auth/me");
      const data = await readJson(response);
      els.staffUser.textContent = data && data.username ? data.username : "";
    } catch (error) {
      if (!state.redirecting) {
        setStaffStatus("Could not load staff account: " + error.message, true);
      }
    }
  }

  async function decideRefund(threadId, decision, reason) {
    if (state.redirecting || state.staffBusyThreads.has(threadId)) {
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
      if (!state.redirecting) {
        setStaffStatus("Decision failed: " + error.message, true);
      }
    } finally {
      state.staffBusyThreads.delete(threadId);
      renderPendingRefunds();
      if (!state.redirecting) {
        await refreshStaff();
      }
    }
  }

  function ticketStatusLabel(status) {
    return TICKET_STATUS_LABELS[status] || String(status || "-");
  }

  function ticketRequiredText(value) {
    if (value === undefined || value === null || value === "") {
      return "-";
    }
    return String(value);
  }

  function buildDeskTicketCard(ticket) {
    const data = ticket && typeof ticket === "object" ? ticket : {};
    const ticketId = String(data.ticket_id || "");
    const busy = state.deskBusyTickets.has(ticketId);
    const card = make("article", "card ticket-work-card");
    card.append(make("h3", "card-title", ticketId || "Ticket"));
    card.append(make("p", "card-text", data.summary || "(No summary)"));
    card.append(
      make(
        "p",
        "card-meta",
        "Priority: " +
          ticketRequiredText(data.priority) +
          " | Status: " +
          ticketStatusLabel(data.status) +
          " | Category: " +
          ticketRequiredText(data.category)
      )
    );

    const details = make("dl", "detail-list");
    appendDetail(details, "Customer", ticketRequiredText(data.customer_id));
    appendDetail(details, "Order", ticketRequiredText(data.order_id));
    if (data.chat_summary) {
      appendDetail(details, "Chat summary", data.chat_summary);
    }
    if (data.staff_reply) {
      appendDetail(details, "Staff reply", data.staff_reply);
    }
    if (data.internal_note) {
      appendDetail(details, "Internal note", data.internal_note);
    }
    appendDetail(
      details,
      "Reply target",
      typeof data.reply_target_hours === "number"
        ? data.reply_target_hours + "h"
        : "-"
    );
    appendDetail(details, "Reply due", ticketRequiredText(data.reply_due_at));
    appendDetail(details, "Overdue", data.overdue === true ? "Yes" : "No");
    if (data.sku !== undefined && data.sku !== null) {
      appendDetail(details, "SKU", ticketRequiredText(data.sku));
      appendDetail(details, "Refund amount", ticketRequiredText(data.amount));
      appendDetail(
        details,
        "Refund reason",
        ticketRequiredText(data.refund_reason)
      );
    }
    card.append(details);

    const replyId = "ticket-reply-" + ticketId;
    const replyLabel = make("label", "reason-field", "Reply to customer");
    replyLabel.htmlFor = replyId;
    const replyInput = make("textarea", "reason-input");
    replyInput.id = replyId;
    replyInput.rows = 3;
    replyInput.placeholder = "Write a reply to the customer";
    const replyDraft = state.replyDrafts.get(ticketId);
    replyInput.value = replyDraft !== undefined ? replyDraft : "";
    replyInput.addEventListener("input", function () {
      state.replyDrafts.set(ticketId, replyInput.value);
    });
    replyLabel.append(replyInput);
    card.append(replyLabel);

    const replyActions = make("div", "card-actions");
    const replyButton = make("button", "button button-primary", "Send reply");
    replyButton.type = "button";
    replyButton.disabled = busy;
    replyButton.addEventListener("click", function () {
      void replyToTicket(ticketId, replyInput.value);
    });
    replyActions.append(replyButton);
    card.append(replyActions);

    if (
      data.reason === "refund_review" &&
      data.sku !== undefined &&
      data.sku !== null
    ) {
      const rejectId = "ticket-reject-reason-" + ticketId;
      const rejectLabel = make(
        "label",
        "reason-field",
        "Reason for rejecting refund"
      );
      rejectLabel.htmlFor = rejectId;
      const rejectInput = make("input", "reason-input");
      rejectInput.type = "text";
      rejectInput.id = rejectId;
      rejectInput.maxLength = 500;
      rejectInput.placeholder = "Reason if rejecting the refund";
      const rejectDraft = state.rejectDrafts.get(ticketId);
      rejectInput.value = rejectDraft !== undefined ? rejectDraft : "";
      rejectInput.addEventListener("input", function () {
        state.rejectDrafts.set(ticketId, rejectInput.value);
      });
      rejectLabel.append(rejectInput);
      card.append(rejectLabel);

      const refundActions = make("div", "card-actions");
      const approveButton = make(
        "button",
        "button button-approve",
        "Approve refund"
      );
      approveButton.type = "button";
      approveButton.disabled = busy;
      approveButton.addEventListener("click", function () {
        void decideTicketRefund(ticketId, "approve", "");
      });
      const rejectButton = make(
        "button",
        "button button-reject",
        "Reject refund"
      );
      rejectButton.type = "button";
      rejectButton.disabled = busy;
      rejectButton.addEventListener("click", function () {
        void decideTicketRefund(ticketId, "reject", rejectInput.value);
      });
      refundActions.append(approveButton, rejectButton);
      card.append(refundActions);
    }
    return card;
  }

  function renderDeskTickets() {
    if (!els.deskTicketsList) {
      return;
    }
    els.deskTicketsList.replaceChildren();
    if (state.deskTickets.length === 0) {
      els.deskTicketsList.append(
        make("p", "empty-state", "No customer tickets yet.")
      );
      return;
    }
    state.deskTickets.forEach(function (ticket) {
      els.deskTicketsList.append(buildDeskTicketCard(ticket));
    });
  }

  async function replyToTicket(ticketId, text) {
    if (state.redirecting || state.deskBusyTickets.has(ticketId)) {
      return;
    }
    const reply = typeof text === "string" ? text.trim() : "";
    if (!reply) {
      setStaffStatus("Enter a reply before sending.", true);
      return;
    }
    state.deskBusyTickets.add(ticketId);
    renderDeskTickets();
    setStaffStatus("Sending reply...", false);
    let saved = false;
    try {
      const response = await fetch("/staff/tickets/" + encodeURIComponent(ticketId) + "/reply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: reply }),
      });
      await readJson(response);
      state.replyDrafts.delete(ticketId);
      saved = true;
      setStaffStatus("Reply sent for " + ticketId + ".", false);
    } catch (error) {
      if (!state.redirecting) {
        setStaffStatus("Reply failed: " + error.message, true);
      }
    } finally {
      state.deskBusyTickets.delete(ticketId);
      renderDeskTickets();
      if (saved && !state.redirecting) {
        await refreshStaff();
      }
    }
  }

  async function decideTicketRefund(ticketId, decision, reason) {
    if (state.redirecting || state.deskBusyTickets.has(ticketId)) {
      return;
    }
    const rejecting = decision === "reject";
    const rejectionReason = typeof reason === "string" ? reason.trim() : "";
    if (rejecting && !rejectionReason) {
      setStaffStatus("Enter a reason before rejecting the refund.", true);
      return;
    }
    state.deskBusyTickets.add(ticketId);
    renderDeskTickets();
    setStaffStatus(
      rejecting ? "Rejecting refund..." : "Approving refund...",
      false
    );
    let saved = false;
    try {
      let response;
      if (rejecting) {
        response = await fetch("/staff/tickets/" + encodeURIComponent(ticketId) + "/reject", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ reason: rejectionReason }),
        });
      } else {
        response = await fetch("/staff/tickets/" + encodeURIComponent(ticketId) + "/approve", {
          method: "POST",
        });
      }
      await readJson(response);
      if (rejecting) {
        state.rejectDrafts.delete(ticketId);
      }
      saved = true;
      setStaffStatus(
        rejecting ? "Refund rejected." : "Refund approved.",
        false
      );
    } catch (error) {
      if (!state.redirecting) {
        setStaffStatus("Refund decision failed: " + error.message, true);
      }
    } finally {
      state.deskBusyTickets.delete(ticketId);
      renderDeskTickets();
      if (saved && !state.redirecting) {
        await refreshStaff();
      }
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
    if (state.staffLoading || state.redirecting) {
      return;
    }
    state.staffLoading = true;
    try {
      const responses = await Promise.all([
        fetch("/tickets"),
        fetch("/refunds"),
        fetch("/logs/summary"),
        fetch("/pending-refunds"),
        fetch("/staff/tickets"),
      ]);
      const tickets = await readJson(responses[0]);
      const refunds = await readJson(responses[1]);
      const summary = await readJson(responses[2]);
      const pending = await readJson(responses[3]);
      const deskTickets = await readJson(responses[4]);
      state.deskTickets = Array.isArray(deskTickets) ? deskTickets : [];
      state.tickets = Array.isArray(tickets) ? tickets : [];
      state.refunds = Array.isArray(refunds) ? refunds : [];
      state.summary = summary && typeof summary === "object" ? summary : null;
      state.pendingByThread = new Map();
      if (Array.isArray(pending)) {
        pending.forEach(function (item) {
          if (!item || typeof item !== "object" || typeof item.thread_id !== "string") {
            return;
          }
          const threadPending = state.pendingByThread.get(item.thread_id) || [];
          threadPending.push(item);
          state.pendingByThread.set(item.thread_id, threadPending);
        });
      }
      setStaffStatus("", false);
      renderDeskTickets();
      renderPendingRefunds();
      renderTickets();
      renderRefunds();
      renderSummary();
    } catch (error) {
      if (!state.redirecting) {
        setStaffStatus("Could not refresh staff data: " + error.message, true);
      }
    } finally {
      state.staffLoading = false;
    }
  }

  async function logout() {
    if (els.logoutButton.disabled) {
      return;
    }
    els.logoutButton.disabled = true;
    setStaffStatus("Logging out...", false);
    try {
      const response = await fetch("/auth/logout", { method: "POST" });
      await readJson(response);
      redirectToLogin();
    } catch (error) {
      if (!state.redirecting) {
        setStaffStatus("Could not log out: " + error.message, true);
      }
    } finally {
      els.logoutButton.disabled = false;
    }
  }

  function init() {
    renderDeskTickets();
    renderPendingRefunds();
    renderTickets();
    renderRefunds();
    renderSummary();

    els.refreshStaff.addEventListener("click", function () {
      void refreshStaff();
    });
    els.logoutButton.addEventListener("click", function () {
      void logout();
    });

    void loadStaffUser();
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
