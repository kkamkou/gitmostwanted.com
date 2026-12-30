(function () {
  'use strict';

  var csrfMeta = document.querySelector('meta[name="csrf-token"]');
  var narrow = window.matchMedia('(max-width: 768px)');
  var opener = null;

  function saveRating(url, method) {
    return fetch(url, {
      method: method,
      credentials: 'same-origin',
      headers: { 'X-CSRFToken': csrfMeta ? csrfMeta.getAttribute('content') : '' }
    }).then(function (res) {
      if (!res.ok) {
        throw new Error('HTTP ' + res.status);
      }
    });
  }

  function showError(text) {
    var old = document.querySelector('.toast');
    if (old) {
      old.remove();
    }
    var toast = document.createElement('div');
    toast.className = 'alert-banner alert-danger toast';
    toast.setAttribute('role', 'alert');
    toast.textContent = text;
    document.body.appendChild(toast);
    setTimeout(function () { toast.remove(); }, 6000);
  }

  function ratingFailed() {
    showError('The rating was not saved. Check your connection, or log in again.');
  }

  function initFilters(form) {
    var panel = form.querySelector('.filter-panel');
    var submit = form.querySelector('.filter-submit');
    var pills = form.querySelectorAll('[data-filter]');
    var byKeyboard = false;
    var lastCount = 0;

    // a group kept in the path is written there as __name__, the others go to the query string
    function listUrl() {
      var path = form.dataset.url;
      var params = new URLSearchParams();
      new FormData(form).forEach(function (value, name) {
        if (path.includes('__' + name + '__')) {
          path = path.replace('__' + name + '__', value);
        } else if (value.trim()) {
          params.append(name, value.trim());
        }
      });
      return path + (params.toString() ? '?' + params : '');
    }

    function close() {
      panel.classList.remove('open');
      document.body.classList.remove('has-sheet');
      form.querySelectorAll('.filter-group.open').forEach(function (group) {
        group.classList.remove('open');
      });
      pills.forEach(function (pill) { pill.setAttribute('aria-expanded', 'false'); });
    }

    function refreshCount() {
      var current = ++lastCount;
      submit.textContent = 'Counting…';
      fetch(listUrl(), { credentials: 'same-origin' })
        .then(function (res) { return res.ok ? res.text() : Promise.reject(); })
        .then(function (html) {
          return new DOMParser().parseFromString(html, 'text/html')
            .querySelector('form.filter-bar').dataset.found;
        })
        .then(function (found) {
          return 'Show ' + found + (found === '1' ? ' repository' : ' repositories');
        }, function () { return 'Show repositories'; })
        .then(function (text) {
          if (current === lastCount) {
            submit.textContent = text;
          }
        });
    }

    pills.forEach(function (pill) {
      pill.addEventListener('click', function () {
        var group = document.getElementById(pill.getAttribute('aria-controls'));
        var wasOpen = group.classList.contains('open');
        close();
        if (wasOpen) {
          return;
        }
        pill.setAttribute('aria-expanded', 'true');
        panel.classList.add('open');
        group.classList.add('open');
        if (narrow.matches) {
          document.body.classList.add('has-sheet');
          group.scrollIntoView({ block: 'nearest' });
          return;
        }
        group.style.top = pill.offsetTop + pill.offsetHeight + 6 + 'px';
        group.style.left = Math.min(pill.offsetLeft, form.clientWidth - group.offsetWidth) + 'px';
        (group.querySelector('.filter-find') || group.querySelector('input:checked')).focus();
      });
    });

    form.addEventListener('submit', function (e) {
      e.preventDefault();
      window.location.assign(listUrl());
    });

    // arrow keys also change a radio: apply it with Enter then, not on every step
    panel.addEventListener('keydown', function (e) { byKeyboard = e.key.startsWith('Arrow'); });
    panel.addEventListener('pointerdown', function () { byKeyboard = false; });
    panel.addEventListener('change', function (e) {
      if (e.target.type !== 'radio') {
        return;
      }
      if (narrow.matches) {
        refreshCount();
      } else if (!byKeyboard) {
        window.location.assign(listUrl());
      }
    });

    form.querySelectorAll('.filter-find').forEach(function (input) {
      var options = Array.from(input.parentElement.querySelectorAll('.filter-option'));
      input.addEventListener('input', function () {
        var text = input.value.trim().toLowerCase();
        options.forEach(function (option) {
          option.hidden = !option.querySelector('input').value.toLowerCase().includes(text);
        });
      });
      input.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
          e.preventDefault();
          var first = options.find(function (option) { return !option.hidden; });
          if (first && input.value.trim()) {
            first.click();
          }
        }
      });
    });

    document.addEventListener('click', function (e) {
      if (e.target.closest('[data-filter-close]') || !e.target.closest('.filter-group, .filter-panel, [data-filter]')) {
        close();
      }
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        var opened = form.querySelector('[data-filter][aria-expanded="true"]');
        close();
        if (opened) {
          opened.focus();
        }
      }
    });
  }

  function initRating(root) {
    var cards = Array.from(root.querySelectorAll('.rate-card'));
    var undo = root.querySelector('[data-rate-undo]');
    var actions = root.querySelector('.rate-actions');
    var next = root.querySelector('[data-rate-next]');
    var labels = { like: 'Liked', neutral: 'Not sure about', dislike: 'Not for me:' };
    var given = [];
    var saving = false;

    function render() {
      var index = given.length;
      cards.forEach(function (card, i) { card.hidden = i !== index; });
      root.querySelector('[data-rate-end]').hidden = index < cards.length;
      actions.hidden = index >= cards.length;
      root.querySelector('progress').value = index;
      root.querySelector('[data-rate-done]').textContent = index;
      var names = cards.slice(index + 1, index + 4).map(function (card) { return card.dataset.name; });
      next.textContent = names.length ? 'Up next: ' + names.join(', ') : '';
      undo.hidden = !index;
      if (index) {
        undo.querySelector('span').textContent =
          'Undo “' + labels[given[index - 1]] + ' ' + cards[index - 1].dataset.name + '”';
      }
    }

    function save(url, method, apply) {
      if (saving) {
        return;
      }
      saving = true;
      saveRating(url, method)
        .then(function () { apply(); render(); }, ratingFailed)
        .then(function () { saving = false; });
    }

    function rate(attitude) {
      var card = cards[given.length];
      if (card) {
        save(card.dataset.url + '/' + attitude, 'POST', function () { given.push(attitude); });
      }
    }

    function undoLast() {
      if (given.length) {
        save(cards[given.length - 1].dataset.url, 'DELETE', function () { given.pop(); });
      }
    }

    actions.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-rate]');
      if (btn) {
        rate(btn.dataset.rate);
      }
    });
    undo.addEventListener('click', undoLast);

    document.addEventListener('keydown', function (e) {
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || e.target.closest('input, select, textarea') ||
          document.querySelector('.modal-backdrop.open, .filter-panel.open')) {
        return;
      }
      var attitude = { ArrowLeft: 'dislike', ArrowDown: 'neutral', ArrowRight: 'like' }[e.key];
      var link = root.querySelector('.rate-card:not([hidden]) [data-key="' + CSS.escape(e.key.toLowerCase()) + '"]');
      if (attitude && given.length < cards.length) {
        e.preventDefault();
        rate(attitude);
      } else if (e.key.toLowerCase() === 'z') {
        undoLast();
      } else if (link) {
        link.click();
      }
    });
    render();
  }

  function rateCase(button) {
    if (!button.classList.contains('secondary')) {
      return;
    }
    // looked up now, another case can be open when the rating is saved
    var figures = document.querySelectorAll('.case-photo [data-look], .suspect.is-picked');
    saveRating(button.dataset.url, 'POST').then(function () {
      button.parentElement.querySelectorAll('.attitude').forEach(function (sib) {
        sib.classList.remove('active-like', 'active-neutral', 'active-dislike');
        sib.classList.add('secondary');
        sib.setAttribute('aria-pressed', 'false');
      });
      button.classList.remove('secondary');
      button.classList.add(button.dataset.activeClass);
      button.setAttribute('aria-pressed', 'true');
      var attitude = button.dataset.activeClass.replace('active-', '');
      figures.forEach(function (figure) {
        var old = figure.dataset.look;
        figure.dataset.look = attitude === 'neutral' ? figure.dataset.grade : attitude;
        figure.querySelectorAll('use[href$="-' + old + '"]').forEach(function (use) {
          use.setAttribute('href', use.getAttribute('href').slice(0, -old.length) + figure.dataset.look);
        });
      });
    }, ratingFailed);
  }

  // the case file is replaced in place, without scripts the links load the same page
  function initCases(box) {
    var lastCase = 0;

    function show(url, isNew) {
      var current = ++lastCase;
      fetch(url, { credentials: 'same-origin' })
        .then(function (res) { return res.ok ? res.text() : Promise.reject(); })
        .then(function (html) {
          if (current !== lastCase) {
            return;
          }
          var doc = new DOMParser().parseFromString(html, 'text/html');
          var picked = doc.querySelector('.suspect.is-picked a');
          box.innerHTML = doc.querySelector('[data-case]').innerHTML;
          document.querySelectorAll('.suspect').forEach(function (suspect) {
            suspect.classList.toggle('is-picked', Boolean(picked) &&
              suspect.querySelector('a').getAttribute('href') === picked.getAttribute('href'));
          });
          if (isNew) {
            history.pushState(null, '', url);
            goToCase();
          }
        })
        .catch(function () { window.location.assign(url); });
    }

    function goToCase() {
      box.firstElementChild.focus({ preventScroll: true });
      box.scrollIntoView();
    }

    document.addEventListener('click', function (e) {
      var link = e.target.closest('.suspect a');
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) {
        return;
      }
      e.preventDefault();
      if (link.closest('.is-picked')) {
        goToCase();
      } else {
        show(link.href, true);
      }
    });
    window.addEventListener('popstate', function () { show(window.location.href, false); });
  }

  function openModal(modalId) {
    var modal = document.getElementById(modalId);
    if (!modal) {
      return;
    }
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    opener = document.activeElement;
    document.querySelector('.app-shell').inert = true;
    (modal.querySelector('input.form-input') || modal.querySelector('[data-modal-close]')).focus();
  }

  function closeModal(modal) {
    if (!modal) {
      return;
    }
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
    if (!document.querySelector('.modal-backdrop.open')) {
      document.body.style.overflow = '';
      document.querySelector('.app-shell').inert = false;
    }
    // the menu the dialog was opened from is closed by now, its own button gets the focus then
    var target = [opener, document.querySelector('.user-menu-trigger'), document.querySelector('.nav-account')]
      .find(function (el) { return el && el.offsetParent; });
    if (target) {
      target.focus();
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    var themeToggle = document.getElementById('themeToggle');
    if (themeToggle) {
      themeToggle.addEventListener('click', function () {
        var current = document.documentElement.getAttribute('data-theme') || 'dark';
        var next = current === 'dark' ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', next);
        try {
          localStorage.setItem('gmw-theme', next);
        } catch (e) {}
      });
    }

    var userDropdown = document.querySelector('.user-dropdown');
    if (userDropdown) {
      var trigger = userDropdown.querySelector('.user-menu-trigger');
      trigger.addEventListener('click', function (e) {
        e.stopPropagation();
        var isOpen = userDropdown.classList.toggle('open');
        trigger.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
      });
      document.addEventListener('click', function () {
        userDropdown.classList.remove('open');
        trigger.setAttribute('aria-expanded', 'false');
      });
    }

    var account = document.getElementById('account');
    var accountBtn = document.querySelector('.nav-account');
    document.addEventListener('click', function (e) {
      var open = accountBtn.contains(e.target) ? !account.classList.contains('open') :
        account.classList.contains('open') && account.contains(e.target) && !e.target.closest('[data-modal-open]');
      account.classList.toggle('open', open);
      accountBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });

    document.querySelectorAll('form.filter-bar').forEach(initFilters);
    document.querySelectorAll('#rate').forEach(initRating);

    document.querySelectorAll('[data-case]').forEach(initCases);

    document.querySelectorAll('[data-copy-link]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        navigator.clipboard.writeText(window.location.origin + window.location.pathname).then(function () {
          btn.querySelector('span').textContent = 'Copied';
        }, function () { showError('The link could not be copied.'); });
      });
    });

    document.querySelectorAll('[data-modal-open]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        if (userDropdown) {
          userDropdown.classList.remove('open');
          userDropdown.querySelector('.user-menu-trigger').setAttribute('aria-expanded', 'false');
        }
        openModal(btn.getAttribute('data-modal-open'));
      });
    });

    document.addEventListener('click', function (e) {
      var rating = e.target.closest('.attitude');
      if (rating) {
        rateCase(rating);
        return;
      }
      var closeBtn = e.target.closest('[data-modal-close]');
      if (closeBtn) {
        closeModal(closeBtn.closest('.modal-backdrop'));
        return;
      }
      if (e.target.classList && e.target.classList.contains('modal-backdrop')) {
        closeModal(e.target);
      }
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        document.querySelectorAll('.modal-backdrop.open').forEach(closeModal);
        if (userDropdown) {
          userDropdown.classList.remove('open');
          userDropdown.querySelector('.user-menu-trigger').setAttribute('aria-expanded', 'false');
        }
        if (document.activeElement && document.activeElement.classList.contains('search-input')) {
          document.activeElement.blur();
        }
        return;
      }

      if (e.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes((document.activeElement || {}).tagName)) {
        var searchInput = document.querySelector('.search-input');
        if (searchInput) {
          e.preventDefault();
          searchInput.focus();
          searchInput.select();
        }
      }
    });
  });
})();
