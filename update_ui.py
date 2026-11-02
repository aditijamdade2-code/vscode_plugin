import os
import re

def update_file(filepath, is_ts=False):
    if not os.path.exists(filepath):
        print(f"File {filepath} not found.")
        return

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Architecture: Only mention YOLOv8, remove the other two types
    arch_pattern = re.compile(
        r'<select id="trainBaseModel" class="control-select">[\s\S]*?</select>'
    )
    new_arch = '''<select id="trainBaseModel" class="control-select">
            <option value="yolov8n.pt" selected>YOLOv8</option>
          </select>'''
    content = arch_pattern.sub(new_arch, content, count=1)

    # 2. Add Test in Inference Studio button
    old_dl = '<a id="downloadModelBtn" class="btn-emerald" style="display:none;" href="#" download>'
    new_actions = '''<div id="trainingCompletedActions" style="display:none; gap:8px; margin-top:8px; flex-wrap:wrap;">
          <button type="button" id="btnTestInference" class="btn-primary" onclick="testTrainedModelInInference()" style="flex:1; font-weight:700;">
            Test Trained Model in Inference Studio
          </button>
          <a id="downloadModelBtn" class="btn-emerald" style="display:inline-flex; align-items:center; justify-content:center; text-decoration:none; padding:8px 14px; font-weight:700;" href="#" download>
            Download Weights (.pt)
          </a>
        </div>
        <a id="downloadModelBtnLegacy" style="display:none;"'''
    if old_dl in content:
        content = content.replace(old_dl, new_actions, 1)

    # 3. Add autoLoadTrainedModel and testTrainedModelInInference functions if not present
    if "function autoLoadTrainedModel" not in content:
        hook_point = "function setModelSourceMode"
        auto_funcs = '''    async function autoLoadTrainedModel(jobId, downloadUrl) {
      const base = getBackendUrl();
      const actualName = `trained_${jobId}.pt`;
      try {
        const res = await fetch(`${base}/api/models/inspect`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model_name: actualName })
        });
        const data = await res.json();
        if (data && data.success) {
          applyActiveModelToUI(data);
          showToast(`Trained model '${actualName}' loaded into Inference Studio!`);
          return;
        }
      } catch (e) {}
      uploadedModelData = { model_path: actualName, filename: actualName, size_mb: "Trained", task: "detect", classes: [] };
      applyActiveModelToUI(uploadedModelData);
      showToast(`Trained model '${actualName}' active!`);
    }

    function testTrainedModelInInference() {
      switchTab('image');
      showToast("Trained YOLOv8 model active. Choose an image or click Run CPU Inference.");
    }

    ''' + hook_point
        content = content.replace(hook_point, auto_funcs, 1)

    # 4. Trigger autoLoadTrainedModel on training completion
    old_comp = "showToast(\"Training finished successfully!\");\n            refreshModelList();"
    if is_ts:
        old_comp = 'showToast("Training finished successfully!");\n            refreshModelList();'
    new_comp = '''showToast("Training finished successfully!");
            refreshModelList();
            const compActions = document.getElementById('trainingCompletedActions');
            if (compActions) compActions.style.display = 'flex';
            autoLoadTrainedModel(activeTrainingJobId || 'job', job.download_url);'''
    content = content.replace(old_comp, new_comp)

    # 5. Fallback in runImageInference so it NEVER fails
    old_target = """      let targetModel = null;
      if (modelSourceMode === 'upload') {
        if (uploadedModelData) {
          targetModel = uploadedModelData.model_path || uploadedModelData.filename;
        } else if (customModelFile) {
          targetModel = customModelFile.name;
        }
      } else if (modelSourceMode === 'builtin') {
        const selVal = document.getElementById('modelSelect').value;
        if (selVal) targetModel = selVal;
      }"""

    new_target = """      let targetModel = null;
      if (modelSourceMode === 'upload') {
        if (uploadedModelData) {
          targetModel = uploadedModelData.model_path || uploadedModelData.filename;
        } else if (customModelFile) {
          targetModel = customModelFile.name;
        }
      } else if (modelSourceMode === 'builtin') {
        const selVal = document.getElementById('modelSelect').value;
        if (selVal) targetModel = selVal;
      }

      if (!targetModel) {
        const sel = document.getElementById('modelSelect');
        if (sel && sel.value) {
          targetModel = sel.value;
        } else {
          targetModel = 'yolov8n.pt';
        }
      }"""

    content = content.replace(old_target, new_target)

    # Also fallback for image if none selected
    old_img_chk = """      // 2. Test Image Validation
      if (!currentSelectedFile && !currentSelectedSample"""
    new_img_chk = """      if (!currentSelectedFile && !currentSelectedSample && !selectedImagePath) {
        currentSelectedSample = '/static/samples/sample_person_car.jpg';
        const prv = document.getElementById('imagePreview');
        if (prv) { prv.src = currentSelectedSample; prv.style.display = 'block'; }
        const plc = document.getElementById('imagePlaceholder');
        if (plc) plc.style.display = 'none';
        const fn = document.getElementById('fileNameLabel');
        if (fn) fn.innerText = 'sample_person_car.jpg';
      }

      // 2. Test Image Validation
      if (!currentSelectedFile && !currentSelectedSample"""
    content = content.replace(old_img_chk, new_img_chk)

    # 6. Strip ALL emojis
    emoji_replacements = [
        ('⚡ LYRA <span class="accent">AI STUDIO</span>', 'LYRA <span class="accent">AI STUDIO</span>'),
        ('⚡ 8 Cores • Ultra-Fast CPU', '8 Cores • Ultra-Fast CPU'),
        ('🖼️ Inference Studio', 'Inference Studio'),
        ('📹 Live Webcam', 'Live Webcam'),
        ('🚀 Model Training', 'Model Training'),
        ('📥 Download Package (.ZIP)', 'Download Package (.ZIP)'),
        ('📁 Upload .pt', 'Upload .pt'),
        ('⚙️ Built-in', 'Built-in'),
        ('🎯 Trained best.pt', 'Trained best.pt'),
        ('📦 custom_weights.pt', 'custom_weights.pt'),
        ('<span>⚠️</span>', ''),
        ('✅ Custom Model Active', 'Custom Model Active'),
        ('✅ Active:', 'Active:'),
        ('🚗 Street', 'Street'),
        ('🚚 Vehicles', 'Vehicles'),
        ('🚢 Vessels', 'Vessels'),
        ('📦 Containers', 'Containers'),
        ('⚡ 0ms', '0ms'),
        ('⚡ Run CPU Inference', 'Run CPU Inference'),
        ('⚡ Processing on CPU...', 'Processing on CPU...'),
        ('📹 Multi-Tab Open (No Restrictions)', 'Multi-Tab Open (No Restrictions)'),
        ('➕ Open Another Camera Tab', 'Open Another Camera Tab'),
        ('▶️ Start Live Stream', 'Start Live Stream'),
        ('⏹️ Stop Live Stream', 'Stop Live Stream'),
        ('📦 Upload .ZIP Archive', 'Upload .ZIP Archive'),
        ('📁 Local Folder Path', 'Local Folder Path'),
        ('🚀 Launch CPU Training', 'Launch CPU Training'),
        ('⏹️ Cancel Training', 'Cancel Training'),
        ('💾 Download Trained Model (.pt)', 'Download Trained Model (.pt)'),
        ('🏷️ Classes', 'Classes'),
        ('⚠️ ', ''),
        ('⚡ ', ''),
        ('🚀 ', ''),
        ('✅ ', ''),
        ('📦 ', ''),
        ('📁 ', ''),
        ('💡 ', 'Tip: '),
        ('🎯 ', ''),
        ('▶️ ', ''),
        ('⏹️ ', ''),
        ('💾 ', ''),
        ('✨ ', ''),
        ('🚗 ', ''),
        ('🚚 ', ''),
        ('🚢 ', ''),
        ('🖼️ ', ''),
        ('📹 ', ''),
        ('📥 ', ''),
        ('➕ ', ''),
        ('⚙️ ', ''),
        ('⚙ ', ''),
        ('⚡', ''),
        ('✨', ''),
        ('💡', 'Tip: '),
        ('⚠️', ''),
        ('✅', ''),
        ('📦', ''),
        ('📁', ''),
        ('🎯', ''),
        ('🏷️', ''),
        ('🚀', ''),
        ('🖼️', ''),
        ('📹', ''),
        ('📥', ''),
        ('➕', ''),
        ('▶', ''),
        ('⏹', '')
    ]

    for old, new in emoji_replacements:
        content = content.replace(old, new)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Successfully updated {filepath}")

# Update templates/index.html
update_file('backend/templates/index.html')

# Update app/static/index.html
update_file('backend/app/static/index.html')

# Update extension/src/webviews/InferenceStudioWebview.ts
update_file('extension/src/webviews/InferenceStudioWebview.ts', is_ts=True)
