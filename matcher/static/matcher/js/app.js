document.addEventListener('DOMContentLoaded', function () {
  var sidebar = document.getElementById('appSidebar');
  var overlay = document.getElementById('sidebarOverlay');
  var toggle = document.getElementById('menuToggle');
  var authMenu = document.getElementById('authMenu');
  var authMenuToggle = document.getElementById('authMenuToggle');

  function setAuthMenuOpen(isOpen) {
    if (!authMenu || !authMenuToggle) return;
    authMenu.classList.toggle('open', isOpen);
    authMenuToggle.setAttribute('aria-expanded', String(isOpen));
    authMenuToggle.setAttribute('aria-label', isOpen ? 'Close account navigation' : 'Open account navigation');
  }

  if (authMenuToggle) {
    authMenuToggle.addEventListener('click', function () {
      setAuthMenuOpen(!authMenu.classList.contains('open'));
    });
  }

  function openSidebar() {
    if (sidebar) sidebar.classList.add('open');
    if (overlay) overlay.classList.add('show');
    if (toggle) toggle.setAttribute('aria-expanded', 'true');
  }
  function closeSidebar() {
    if (sidebar) sidebar.classList.remove('open');
    if (overlay) overlay.classList.remove('show');
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
  }

  if (toggle) {
    toggle.addEventListener('click', function () {
      if (sidebar && sidebar.classList.contains('open')) closeSidebar(); else openSidebar();
    });
  }
  if (overlay) overlay.addEventListener('click', closeSidebar);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeSidebar();
    if (e.key === 'Escape') setAuthMenuOpen(false);
  });

  function bindFileInput(input, targetId) {
    if (!input) return;
    var target = targetId ? document.getElementById(targetId) : null;
    var zone = input.closest('[data-drop-zone]');
    function updateLabel() {
      if (!target) return;
      if (input.files && input.files.length > 0) {
        target.textContent = input.files[0].name;
        target.classList.add('selected');
      } else {
        target.textContent = target.getAttribute('data-default') || 'No file selected';
        target.classList.remove('selected');
      }
    }
    input.addEventListener('change', updateLabel);
    if (zone) {
      ['dragenter', 'dragover'].forEach(function (evt) {
        zone.addEventListener(evt, function (e) { e.preventDefault(); zone.classList.add('dragover'); });
      });
      ['dragleave', 'drop'].forEach(function (evt) {
        zone.addEventListener(evt, function (e) {
          e.preventDefault();
          zone.classList.remove('dragover');
          if (evt === 'drop' && e.dataTransfer && e.dataTransfer.files.length) {
            input.files = e.dataTransfer.files;
            updateLabel();
          }
        });
      });
    }
  }

  document.querySelectorAll('[data-file-input]').forEach(function (input) {
    bindFileInput(input, input.getAttribute('data-file-label-target'));
  });
  bindFileInput(document.getElementById('id_job_description'), 'jd-file-name');
  bindFileInput(document.getElementById('id_resume_zip'), 'zip-file-name');

  document.querySelectorAll('[data-loading-form]').forEach(function (form) {
    form.addEventListener('submit', function () {
      var btn = form.querySelector('[data-loading-button]');
      if (!btn || btn.disabled) return;
      var loadingText = btn.getAttribute('data-loading-text') || 'Processing...';
      btn.disabled = true;
      btn.dataset.originalText = btn.innerHTML;
      btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>' + loadingText;
    });
  });
});
