(() => {
  const $ = id => document.getElementById(id);
  const dialog = $("agentDialog");
  if (!dialog) return;
  let providers = [];
  let config = {configured:false};
  let busy = false;
  const connectionHeaders = () => {
    const id = localStorage.getItem("elasticLensActiveConnection");
    return id ? {"X-Elastic-Lens-Connection": id} : {};
  };
  async function request(path, options={}) {
    const response = await fetch(path, {
      ...options,
      headers: {"Content-Type":"application/json", ...connectionHeaders(), ...(options.headers||{})}
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || data.detail || `Request failed (${response.status})`);
    return data;
  }
  function settingsMessage(message, isError=false) {
    $("agentSettingsMessage").textContent = message;
    $("agentSettingsMessage").className = isError ? "error" : "success";
  }
  function selectedPayload() {
    return {
      provider: $("agentProvider").value,
      model: $("agentModel").value.trim(),
      api_key: $("agentApiKey").value,
      base_url: $("agentBaseUrl").value.trim()
    };
  }
  function providerChanged() {
    const provider = providers.find(item => item.id === $("agentProvider").value);
    if (provider && provider.base_url && !$("agentBaseUrl").dataset.edited) $("agentBaseUrl").value = provider.base_url;
    $("agentApiKey").placeholder = provider?.id === "ollama" ? "Not required for local Ollama" : "Paste your provider API key";
  }
  async function loadSettings() {
    const data = await request("/api/agent/providers");
    providers = data.providers || [];
    config = data.config || {configured:false};
    $("agentProvider").innerHTML = providers.map(item => `<option value="${item.id}">${item.name}</option>`).join("");
    if (config.configured) {
      $("agentProvider").value = config.provider;
      $("agentModel").value = config.model || "";
      $("agentBaseUrl").dataset.edited = "";
      $("agentBaseUrl").value = config.base_url || providers.find(item => item.id === config.provider)?.base_url || "";
      $("agentProviderStatus").textContent = `${providers.find(item => item.id === config.provider)?.name || config.provider} · ${config.model}${config.has_api_key ? " · key saved" : ""}`;
      $("agentSettings").classList.add("hidden");
    } else {
      $("agentProviderStatus").textContent = "AI provider not configured";
      $("agentSettings").classList.remove("hidden");
      $("agentModel").value = "";
      $("agentApiKey").value = "";
      $("agentBaseUrl").dataset.edited = "";
    }
    providerChanged();
  }
  function addMessage(role, content) {
    const empty = $("agentMessages").querySelector(".agent-welcome");
    if (empty) empty.remove();
    const node = document.createElement("div");
    node.className = "agent-message " + role;
    const label = document.createElement("small");
    label.textContent = role === "user" ? "YOU" : "ELASTIC LENS AGENT";
    const body = document.createElement("div");
    body.className = "agent-message-body";
    body.textContent = content;
    node.append(label, body);
    $("agentMessages").append(node);
    $("agentMessages").scrollTop = $("agentMessages").scrollHeight;
    return body;
  }
  $("openAgentButton").addEventListener("click", async () => {
    dialog.showModal();
    try { await loadSettings(); }
    catch (error) { $("agentProviderStatus").textContent = "Could not load provider settings: " + error.message; }
    $("agentMessage").focus();
  });
  $("closeAgentButton").addEventListener("click", () => dialog.close());
  $("agentSettingsButton").addEventListener("click", () => $("agentSettings").classList.toggle("hidden"));
  $("agentProvider").addEventListener("change", () => {
    $("agentBaseUrl").dataset.edited = "";
    providerChanged();
  });
  $("agentBaseUrl").addEventListener("input", () => $("agentBaseUrl").dataset.edited = "1");
  $("testAgentProvider").addEventListener("click", async () => {
    const payload = selectedPayload();
    if (!payload.model) return settingsMessage("Enter a model ID first.", true);
    const button = $("testAgentProvider");
    button.disabled = true; button.textContent = "Testing…";
    try {
      const result = await request("/api/agent/test", {method:"POST", body:JSON.stringify(payload)});
      settingsMessage("Connected successfully. " + (result.message || ""));
    } catch (error) { settingsMessage(error.message, true); }
    finally { button.disabled = false; button.textContent = "Test provider"; }
  });
  $("saveAgentConfig").addEventListener("click", async () => {
    const payload = selectedPayload();
    if (!payload.model) return settingsMessage("Enter a model ID.", true);
    const button = $("saveAgentConfig");
    button.disabled = true; button.textContent = "Saving…";
    try {
      config = await request("/api/agent/config", {method:"PUT", body:JSON.stringify(payload)});
      $("agentApiKey").value = "";
      const provider = providers.find(item => item.id === config.provider);
      $("agentProviderStatus").textContent = `${provider?.name || config.provider} · ${config.model}${config.has_api_key ? " · key saved" : ""}`;
      settingsMessage("Provider settings saved. Your API key is encrypted at rest.");
    } catch (error) { settingsMessage(error.message, true); }
    finally { button.disabled = false; button.textContent = "Save provider"; }
  });
  $("agentChatForm").addEventListener("submit", async event => {
    event.preventDefault();
    if (busy) return;
    const message = $("agentMessage").value.trim();
    if (!message) return;
    if (!config.configured) {
      $("agentSettings").classList.remove("hidden");
      settingsMessage("Configure and save an AI provider before chatting.", true);
      return;
    }
    $("agentMessage").value = "";
    addMessage("user", message);
    const responseNode = addMessage("assistant", "Investigating your cluster…");
    busy = true; $("sendAgentMessage").disabled = true;
    try {
      const result = await request("/api/agent/chat", {method:"POST", body:JSON.stringify({message})});
      responseNode.textContent = result.answer || "The agent returned an empty response.";
    } catch (error) {
      responseNode.textContent = "Agent error: " + error.message;
    } finally {
      busy = false; $("sendAgentMessage").disabled = false; $("agentMessage").focus();
    }
  });
})();