document.addEventListener("DOMContentLoaded", () => {
  const capabilitiesList = document.getElementById("capabilities-list");
  const capabilitySelect = document.getElementById("capability");
  const registerForm = document.getElementById("register-form");
  const messageDiv = document.getElementById("message");
  const authButton = document.getElementById("auth-button");
  const logoutButton = document.getElementById("logout-button");
  const authStatus = document.getElementById("auth-status");
  const loginModal = document.getElementById("login-modal");
  const loginForm = document.getElementById("login-form");
  const cancelLoginButton = document.getElementById("cancel-login");
  const approvalsContainer = document.getElementById("approvals-container");
  const pendingList = document.getElementById("pending-list");
  const registerHeading = document.getElementById("register-heading");
  const registerSubmit = document.getElementById("register-submit");

  const SESSION_STORAGE_KEY = "sessionToken";
  let sessionToken = localStorage.getItem(SESSION_STORAGE_KEY) || "";
  let currentUser = null;

  function getAuthHeaders() {
    if (!sessionToken) {
      return {};
    }
    return {
      "X-Session-Token": sessionToken,
    };
  }

  function showMessage(text, type) {
    messageDiv.textContent = text;
    messageDiv.className = type;
    messageDiv.classList.remove("hidden");

    setTimeout(() => {
      messageDiv.classList.add("hidden");
    }, 5000);
  }

  function clearSession() {
    sessionToken = "";
    currentUser = null;
    localStorage.removeItem(SESSION_STORAGE_KEY);
  }

  function isPracticeLead() {
    return currentUser && currentUser.role === "practice_lead";
  }

  function updateAuthUI() {
    if (isPracticeLead()) {
      authStatus.textContent = `Logged in as ${currentUser.username}`;
      authButton.classList.add("hidden");
      logoutButton.classList.remove("hidden");
      approvalsContainer.classList.remove("hidden");
      registerHeading.textContent = "Practice Lead: Register Consultant";
      registerSubmit.textContent = "Register Consultant";
    } else {
      authStatus.textContent = "Browsing as Consultant";
      authButton.classList.remove("hidden");
      logoutButton.classList.add("hidden");
      approvalsContainer.classList.add("hidden");
      registerHeading.textContent = "Request Capability Registration";
      registerSubmit.textContent = "Submit Request";
    }
  }

  async function restoreSession() {
    if (!sessionToken) {
      updateAuthUI();
      return;
    }

    try {
      const response = await fetch("/auth/me", {
        headers: getAuthHeaders(),
      });

      if (!response.ok) {
        clearSession();
        updateAuthUI();
        return;
      }

      const result = await response.json();
      currentUser = result.user;
      updateAuthUI();
      await fetchPendingApprovals();
    } catch (error) {
      clearSession();
      updateAuthUI();
      console.error("Failed to restore session:", error);
    }
  }

  async function fetchPendingApprovals() {
    if (!isPracticeLead()) {
      pendingList.innerHTML = "<p>No pending approvals.</p>";
      return;
    }

    try {
      const response = await fetch("/registrations/pending", {
        headers: getAuthHeaders(),
      });
      const result = await response.json();

      if (!response.ok) {
        showMessage(result.detail || "Failed to load pending approvals", "error");
        return;
      }

      if (!result.items || result.items.length === 0) {
        pendingList.innerHTML = "<p>No pending approvals.</p>";
        return;
      }

      pendingList.innerHTML = result.items
        .map(
          (item) => `
          <div class="pending-item">
            <p><strong>${item.email}</strong> requested <strong>${item.capability_name}</strong></p>
            <p>Practice Area: ${item.practice_area}</p>
            <div class="pending-actions">
              <button class="approve-btn" data-request-id="${item.id}">Approve</button>
              <button class="reject-btn" data-request-id="${item.id}">Reject</button>
            </div>
          </div>
        `
        )
        .join("");

      document.querySelectorAll(".approve-btn").forEach((button) => {
        button.addEventListener("click", handleApproveRequest);
      });
      document.querySelectorAll(".reject-btn").forEach((button) => {
        button.addEventListener("click", handleRejectRequest);
      });
    } catch (error) {
      console.error("Failed to fetch pending approvals:", error);
      showMessage("Failed to load pending approvals", "error");
    }
  }

  async function handleApproveRequest(event) {
    const requestId = event.target.getAttribute("data-request-id");
    try {
      const response = await fetch(`/registrations/${requestId}/approve`, {
        method: "POST",
        headers: getAuthHeaders(),
      });
      const result = await response.json();

      if (!response.ok) {
        showMessage(result.detail || "Failed to approve request", "error");
        return;
      }

      showMessage(result.message, "success");
      await fetchPendingApprovals();
      await fetchCapabilities();
    } catch (error) {
      console.error("Failed to approve request:", error);
      showMessage("Failed to approve request", "error");
    }
  }

  async function handleRejectRequest(event) {
    const requestId = event.target.getAttribute("data-request-id");
    const reason = window.prompt("Optional reason for rejection:", "");

    try {
      const response = await fetch(`/registrations/${requestId}/reject`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...getAuthHeaders(),
        },
        body: JSON.stringify({ reason: reason || null }),
      });
      const result = await response.json();

      if (!response.ok) {
        showMessage(result.detail || "Failed to reject request", "error");
        return;
      }

      showMessage(result.message, "success");
      await fetchPendingApprovals();
    } catch (error) {
      console.error("Failed to reject request:", error);
      showMessage("Failed to reject request", "error");
    }
  }

  // Function to fetch capabilities from API
  async function fetchCapabilities() {
    try {
      const response = await fetch("/capabilities");
      const capabilities = await response.json();

      // Clear loading message
      capabilitiesList.innerHTML = "";
      capabilitySelect.innerHTML = '<option value="">-- Select a capability --</option>';

      // Populate capabilities list
      Object.entries(capabilities).forEach(([name, details]) => {
        const capabilityCard = document.createElement("div");
        capabilityCard.className = "capability-card";

        const availableCapacity = details.capacity || 0;
        const currentConsultants = details.consultants ? details.consultants.length : 0;

        // Create consultants HTML with delete icons
        const consultantsHTML =
          details.consultants && details.consultants.length > 0
            ? `<div class="consultants-section">
              <h5>Registered Consultants:</h5>
              <ul class="consultants-list">
                ${details.consultants
                  .map(
                    (email) =>
                      `<li><span class="consultant-email">${email}</span>${
                        isPracticeLead()
                          ? `<button class="delete-btn" data-capability="${name}" data-email="${email}">Remove</button>`
                          : ""
                      }</li>`
                  )
                  .join("")}
              </ul>
            </div>`
            : `<p><em>No consultants registered yet</em></p>`;

        capabilityCard.innerHTML = `
          <h4>${name}</h4>
          <p>${details.description}</p>
          <p><strong>Practice Area:</strong> ${details.practice_area}</p>
          <p><strong>Industry Verticals:</strong> ${details.industry_verticals ? details.industry_verticals.join(', ') : 'Not specified'}</p>
          <p><strong>Capacity:</strong> ${availableCapacity} hours/week available</p>
          <p><strong>Current Team:</strong> ${currentConsultants} consultants</p>
          <div class="consultants-container">
            ${consultantsHTML}
          </div>
        `;

        capabilitiesList.appendChild(capabilityCard);

        // Add option to select dropdown
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        capabilitySelect.appendChild(option);
      });

      if (isPracticeLead()) {
        document.querySelectorAll(".delete-btn").forEach((button) => {
          button.addEventListener("click", handleUnregister);
        });
      }
    } catch (error) {
      capabilitiesList.innerHTML =
        "<p>Failed to load capabilities. Please try again later.</p>";
      console.error("Error fetching capabilities:", error);
    }
  }

  // Handle unregister functionality
  async function handleUnregister(event) {
    if (!isPracticeLead()) {
      showMessage("Only practice leads can unregister consultants.", "error");
      return;
    }

    const button = event.target;
    const capability = button.getAttribute("data-capability");
    const email = button.getAttribute("data-email");

    try {
      const response = await fetch(
        `/capabilities/${encodeURIComponent(
          capability
        )}/unregister?email=${encodeURIComponent(email)}`,
        {
          method: "DELETE",
          headers: getAuthHeaders(),
        }
      );

      const result = await response.json();

      if (response.ok) {
        showMessage(result.message, "success");

        // Refresh capabilities list to show updated consultants
        await fetchCapabilities();
      } else {
        showMessage(result.detail || "An error occurred", "error");
      }
    } catch (error) {
      showMessage("Failed to unregister. Please try again.", "error");
      console.error("Error unregistering:", error);
    }
  }

  // Handle form submission
  registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const email = document.getElementById("email").value;
    const capability = document.getElementById("capability").value;

    try {
      const endpoint = isPracticeLead()
        ? `/capabilities/${encodeURIComponent(capability)}/register`
        : `/capabilities/${encodeURIComponent(capability)}/request-registration`;

      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...getAuthHeaders(),
        },
        body: JSON.stringify({ email }),
      });

      const result = await response.json();

      if (response.ok) {
        showMessage(result.message, "success");
        registerForm.reset();

        // Refresh capabilities list to show updated consultants
        await fetchCapabilities();
        if (isPracticeLead()) {
          await fetchPendingApprovals();
        }
      } else {
        showMessage(result.detail || "An error occurred", "error");
      }
    } catch (error) {
      showMessage("Failed to submit request. Please try again.", "error");
      console.error("Error registering:", error);
    }
  });

  authButton.addEventListener("click", () => {
    loginModal.classList.remove("hidden");
  });

  cancelLoginButton.addEventListener("click", () => {
    loginModal.classList.add("hidden");
    loginForm.reset();
  });

  logoutButton.addEventListener("click", async () => {
    try {
      if (sessionToken) {
        await fetch("/auth/logout", {
          method: "POST",
          headers: getAuthHeaders(),
        });
      }
    } catch (error) {
      console.error("Failed to log out cleanly:", error);
    }

    clearSession();
    updateAuthUI();
    await fetchCapabilities();
    pendingList.innerHTML = "<p>No pending approvals.</p>";
    showMessage("Logged out.", "success");
  });

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const username = document.getElementById("username").value.trim();
    const password = document.getElementById("password").value;

    try {
      const response = await fetch("/auth/login", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ username, password }),
      });
      const result = await response.json();

      if (!response.ok) {
        showMessage(result.detail || "Login failed", "error");
        return;
      }

      sessionToken = result.token;
      localStorage.setItem(SESSION_STORAGE_KEY, sessionToken);
      currentUser = result.user;
      loginModal.classList.add("hidden");
      loginForm.reset();

      updateAuthUI();
      await fetchCapabilities();
      await fetchPendingApprovals();
      showMessage(`Welcome, ${currentUser.username}.`, "success");
    } catch (error) {
      console.error("Login failed:", error);
      showMessage("Login failed. Please try again.", "error");
    }
  });

  // Initialize app
  restoreSession().then(() => {
    fetchCapabilities();
  });
});
