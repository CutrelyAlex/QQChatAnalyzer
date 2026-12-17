/**
 * QQ聊天记录分析系统 - 文件处理模块
 * 文件加载、成员列表与 Token 估算
 */

// ============ 文件管理 ============

async function loadFileList() {
  try {
    const response = await fetch(`${API_BASE}/files`);
    const data = await response.json();

    if (!data.success) {
      showStatusMessage("error", "无法加载文件列表");
      return;
    }

    const fileSelect = document.getElementById("file-select");
    fileSelect.innerHTML = '<option value="">-- 选择文件 --</option>';

    data.files.forEach((file) => {
      const option = document.createElement("option");
      option.value = file.name;
      option.textContent = `${file.name} (${formatFileSize(file.size)})`;
      fileSelect.appendChild(option);
    });
  } catch (error) {
    console.error("加载文件列表失败:", error);
    showStatusMessage("error", "加载文件列表失败");
  }
}

async function loadFile() {
  const fileSelect = document.getElementById("file-select");
  const filename = fileSelect.value;
  const loadBtn = document.getElementById("load-btn");

  if (!filename) {
    showStatusMessage("error", "请先选择文件");
    return;
  }

  try {
    // 加载中：隐藏主功能区，避免用户误操作
    if (typeof setMainTabsVisible === "function") {
      setMainTabsVisible(false);
    }
    if (loadBtn) {
      loadBtn.disabled = true;
      loadBtn.classList.add("is-loading");
    }
    showStatusMessage("info", "⏳ 正在加载文件，请稍候...");

    const response = await fetch(`${API_BASE}/load`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename }),
    });

    const data = await response.json();

    if (!data.success) {
      showStatusMessage("error", data.error);
      return;
    }

    appState.currentFile = filename;
    appState.memberIndex = buildMemberIndex([]);

    // 更新UI
    document.getElementById("loaded-file").textContent =
      `✅ 已加载: ${filename} (${data.size_mb}MB)`;
    document.getElementById("personal-analyze-btn").disabled = false;
    document.getElementById("group-analyze-btn").disabled = false;
    document.getElementById("network-analyze-btn").disabled = false;

    // 文件加载完成后显示主功能区
    if (typeof setMainTabsVisible === "function") {
      setMainTabsVisible(true);
    }

    // 启用生成按钮
    updateAIPanel();

    // 标记预览筛选器为“未加载”（切换文件时必须重新加载）
    markPreviewFiltersStale(filename);

    // 加载成员列表到 datalist（QQ号/昵称）
    await loadQQList(filename);

    // 异步估算Token（不阻塞UI）
    estimateTokensForFile(filename);

    const details = [data.message, data.message_count + " 条消息", data.member_count + " 位成员"];
    if (data.warnings?.length) details.push(...data.warnings);
    showStatusMessage("success", details.join(" · "));
    updateFooterStatus(`已加载 ${filename}`);
  } catch (error) {
    console.error("加载文件失败:", error);
    showStatusMessage("error", "加载文件失败");
  } finally {
    if (loadBtn) {
      loadBtn.disabled = false;
      loadBtn.classList.remove("is-loading");
    }
  }
}

/**
 * 估算文件的Token数
 * @param {string} filename - 文件名
 */
async function estimateTokensForFile(filename) {
  try {
    const payload = { filename: filename };
    // max_tokens 表示输入聊天采样预算。
    if (typeof appState.aiContextTokens === "number") {
      payload.max_tokens = appState.aiContextTokens;
    }

    const response = await fetch(`${API_BASE}/ai/token-estimate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...payload,
      }),
    });

    if (!response.ok) {
      return;
    }

    const result = await response.json();

    if (result.success && result.estimate) {
      // 保存估算信息供AI配置使用
      appState.tokenEstimate = result.estimate;
      // Token估算完成（日志移除：避免控制台噪音）
    }
  } catch (error) {
    console.error("估算Token时出错:", error);
    // 不显示错误，静默失败
  }
}

async function loadQQList(filename) {
  /**加载成员列表到 datalist 中以供选择（QQ号/昵称）*/
  try {
    const response = await fetch(`${API_BASE}/personal/list/${filename}`);
    const data = await response.json();

    if (!data.success) {
      console.error("加载成员列表失败");
      return;
    }

    const datalist = document.getElementById("qq-list");
    datalist.innerHTML = "";

    // 保存到全局索引：用于“输入QQ或昵称 -> internal id” 的解析
    appState.memberIndex = buildMemberIndex(data.users);

    if (data.users && data.users.length > 0) {
      data.users.forEach((user) => {
        const qq = (user.qq || user.id || "").toString().trim();
        const name = (user.name || "").toString().trim();

        // 1) 以昵称作为主要可选值（更符合“默认检索用昵称”）
        if (name) {
          const optionByName = document.createElement("option");
          optionByName.value = name;
          optionByName.textContent = qq ? `${name}(${qq})` : name;
          datalist.appendChild(optionByName);
        }

        // 2) 同名成员可用 QQ 号或成员 ID 区分
        if (qq && qq !== name) {
          const optionByQQ = document.createElement("option");
          optionByQQ.value = qq;
          optionByQQ.textContent = name ? `${name}(${qq})` : `QQ:${qq}`;
          datalist.appendChild(optionByQQ);
        }
      });
    }
  } catch (error) {
    console.error("加载成员列表失败:", error);
  }
}
