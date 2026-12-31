(() => {
  const $ = id => document.getElementById(id);
  const dialog = $("agentDialog");
  if (!dialog) return;
  let providers = [];
  let config = {configured:false};
  let busy = false;
  let modelTimer = null;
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
    };
  }
  function providerChanged() {
    const provider = providers.find(item => item.id === $("agentProvider").value);
    $("agentApiKey").placeholder = provider?.id === "ollama" ? "Not required for local Ollama" : "Paste your provider API key";
    $("agentApiKey").required = provider?.id !== "ollama";
    $("agentModel").innerHTML = '<option value="">Use provider default model</option>';
    $("agentModel").value = "";
    $("agentModel").disabled = true;
    $("agentModelsHint").textContent = provider?.id === "ollama"
      ? "Loading models installed in your local Ollama instance…"
      : "Enter your API key to load the models available to your account.";
    if (provider?.id === "ollama") loadModels();
  }
  async function loadModels() {
    const provider = $("agentProvider").value;
    const button = $("loadAgentModels");
    button.disabled = true;
    button.textContent = "Loading…";
    try {
      const result = await request("/api/agent/models", {
        method: "POST",
        body: JSON.stringify({provider, api_key: $("agentApiKey").value})
      });
      const select = $("agentModel");
      const previous = select.dataset.selected || "";
      select.innerHTML = '<option value="">Use provider default model</option>' +
        (result.models || []).map(model => {
          const option = document.createElement("option");
          option.value = model;
          option.textContent = model;
          return option.outerHTML;
        }).join("");
      select.disabled = false;
      select.value = (result.models || []).includes(previous) ? previous : "";
      $("agentModelsHint").textContent = result.models?.length
        ? `${result.models.length} models available. Leave this blank to use the provider default (${result.default_model}).`
        : `No models were returned. You can still use the provider default: ${result.default_model}.`;
    } catch (error) {
      $("agentModelsHint").textContent = error.message;
      $("agentModel").disabled = false;
      $("agentModel").innerHTML = '<option value="">Use provider default model</option>';
    } finally {
      button.disabled = false;
      button.textContent = "Load models";
    }
  }
  async function loadSettings() {
    const data = await request("/api/agent/providers");
    providers = data.providers || [];
    config = data.config || {configured:false};
    $("agentProvider").innerHTML = providers.map(item => `<option value="${item.id}">${item.name}</option>`).join("");
    if (config.configured) {
      $("agentProvider").value = config.provider;
      $("agentApiKey").value = "";
      $("agentProviderStatus").textContent = `${providers.find(item => item.id === config.provider)?.name || config.provider} · ${config.model}${config.has_api_key ? " · key saved" : ""}`;
      $("agentSettings").classList.add("hidden");
    } else {
      $("agentProviderStatus").textContent = "AI provider not configured";
      $("agentSettings").classList.remove("hidden");
      $("agentApiKey").value = "";
    }
    providerChanged();
    if (config.configured) {
      $("agentModel").dataset.selected = config.model || "";
      await loadModels();
    }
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
    $("agentApiKey").value = "";
    $("agentModel").dataset.selected = "";
    providerChanged();
  });
  $("agentApiKey").addEventListener("input", () => {
    clearTimeout(modelTimer);
    if ($("agentProvider").value === "ollama") return;
    $("agentModelsHint").textContent = "Loading models when you finish entering the API key…";
    modelTimer = setTimeout(loadModels, 700);
  });
  $("loadAgentModels").addEventListener("click", loadModels);
  $("testAgentProvider").addEventListener("click", async () => {
    const payload = selectedPayload();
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
    const button = $("saveAgentConfig");
    button.disabled = true; button.textContent = "Saving…";
    try {
      config = await request("/api/agent/config", {method:"PUT", body:JSON.stringify(payload)});
      $("agentApiKey").value = "";
      const provider = providers.find(item => item.id === config.provider);
      $("agentProviderStatus").textContent = `${provider?.name || config.provider} · ${config.model}${config.has_api_key ? " · key saved" : ""}`;
      settingsMessage(`Provider settings saved. ${config.model} will be used. Your API key is encrypted at rest.`);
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