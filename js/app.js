const CART_KEY = 'bazilik_cart';
const MAX_QTY = 50;

// --- Корзина (localStorage) ---

function getCart() {
  try {
    const items = new Map();
    for (const item of JSON.parse(localStorage.getItem(CART_KEY) ?? '[]')) {
      const id = Number(item.id);
      if (!Number.isInteger(id) || !Number.isInteger(item.qty) || item.qty < 1) continue;
      const qty = Math.min(MAX_QTY, (items.get(id)?.qty ?? 0) + item.qty);
      items.set(id, { ...item, id, qty });
    }
    return [...items.values()];
  } catch {
    return [];
  }
}

function saveCart(cart) {
  localStorage.setItem(CART_KEY, JSON.stringify(cart));
  updateCartBadge();
}

function updateCartBadge() {
  const totalQty = getCart().reduce((sum, item) => sum + item.qty, 0);
  const badges = document.querySelectorAll('#cart-count, #floating-cart-count');

  badges.forEach(badge => {
    badge.textContent = String(totalQty);
    badge.classList.toggle('is-hidden', totalQty === 0);
  });
}

function addToCart(item) {
  const cart = getCart();
  const existing = cart.find(entry => Number(entry.id) === Number(item.id));

  if (existing) {
    if (existing.qty >= MAX_QTY) {
      alert('В корзине уже 50 порций этого блюда.');
      return false;
    }
    existing.qty += 1;
  } else {
    cart.push({ id: Number(item.id), name: item.name, price: Number(item.price), qty: 1 });
  }
  saveCart(cart);

  const floatingCart = document.querySelector('.floating-cart');
  if (floatingCart) {
    floatingCart.classList.add('is-updated');
    setTimeout(() => {
      floatingCart.classList.remove('is-updated');
    }, 250);
  }
  return true;
}

// --- Создание карточки блюда (без innerHTML) ---

function buildDishCard(dish, withCartBtn) {
  const article = document.createElement('article');
  article.className = 'card';
  article.dataset.id = String(dish.id);
  article.dataset.name = dish.name;
  article.dataset.category = dish.category;
  article.dataset.price = String(dish.price);

  const img = document.createElement('img');
  img.src = dish.image;
  img.alt = dish.name;
  img.width = 600;
  img.height = 400;
  img.loading = 'lazy';

  const body = document.createElement('div');
  body.className = 'card-body';

  const h3 = document.createElement('h3');
  const link = document.createElement('a');
  link.href = `dish.html?id=${dish.id}`;
  link.textContent = dish.name;
  h3.append(link);

  const desc = document.createElement('p');
  desc.className = 'card-desc';
  desc.textContent = `${dish.description} (${dish.weight})`;

  const footer = document.createElement('div');
  footer.className = 'card-footer';

  const price = document.createElement('strong');
  price.className = 'price';
  price.textContent = `${dish.price} ₽`;

  if (withCartBtn) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn btn-primary btn-small js-add-cart';
    btn.textContent = 'В корзину';
    footer.append(price, btn);
  } else {
    const openLink = document.createElement('a');
    openLink.className = 'btn btn-outline';
    openLink.href = `dish.html?id=${dish.id}`;
    openLink.textContent = 'Открыть блюдо';
    footer.append(price, openLink);
  }

  body.append(h3, desc, footer);
  article.append(img, body);
  return article;
}

// --- Главная: популярные блюда с сервера ---

async function initPopular() {
  const grid = document.querySelector('#popular-grid');
  if (!grid) return;

  grid.textContent = 'Загружаем популярные блюда...';
  try {
    const res = await fetch('/api/dishes?popular=1');
    if (!res.ok) throw new Error('Ошибка сервера');
    const dishes = await res.json();

    grid.textContent = '';
    const fragment = document.createDocumentFragment();
    dishes.forEach(dish => fragment.append(buildDishCard(dish, false)));
    grid.append(fragment);
  } catch {
    grid.textContent = 'Не удалось загрузить блюда с сервера.';
  }
}

// --- Меню: загрузка 15 блюд, фильтрация, сортировка и корзина ---

async function initMenu() {
  const grid = document.querySelector('#dish-grid');
  const form = document.querySelector('#filter-form');
  const emptyMsg = document.querySelector('#menu-empty');
  if (!grid || !form) return;

  let cards = [];
  grid.textContent = 'Загружаем меню...';

  try {
    const res = await fetch('/api/dishes');
    if (!res.ok) throw new Error('Ошибка сервера');
    const dishes = await res.json();

    grid.textContent = '';
    const fragment = document.createDocumentFragment();
    dishes.forEach(dish => {
      const card = buildDishCard(dish, true);
      cards.push(card);
      fragment.append(card);
    });
    grid.append(fragment);
  } catch {
    grid.textContent = 'Не удалось загрузить меню с сервера.';
    return;
  }

  const categorySelect = form.querySelector('#category');
  const sortSelect = form.querySelector('#sort');
  const searchInput = form.querySelector('#search');

  const url = new URL(location.href);
  for (const select of [categorySelect, sortSelect]) {
    const saved = url.searchParams.get(select.id);
    if ([...select.options].some(option => option.value === saved)) select.value = saved;
  }
  searchInput.value = url.searchParams.get('search') ?? '';

  function applyFilters() {
    for (const field of [categorySelect, sortSelect, searchInput]) {
      const value = field.value.trim();
      if (value && value !== field.options?.[0].value) url.searchParams.set(field.id, value);
      else url.searchParams.delete(field.id);
    }
    history.replaceState(null, '', url);
    const category = categorySelect.value;
    const query = searchInput.value.trim().toLowerCase();
    const sortMode = sortSelect.value;

    const visible = cards.filter(card => {
      const matchCat = category === 'all' || card.dataset.category === category;
      const name = (card.dataset.name ?? '').toLowerCase();
      return matchCat && name.includes(query);
    });

    if (sortMode === 'price-asc') {
      visible.sort((a, b) => Number(a.dataset.price) - Number(b.dataset.price));
    } else if (sortMode === 'price-desc') {
      visible.sort((a, b) => Number(b.dataset.price) - Number(a.dataset.price));
    }

    cards.forEach(card => card.classList.add('is-hidden'));

    const fragment = document.createDocumentFragment();
    visible.forEach(card => {
      card.classList.remove('is-hidden');
      fragment.append(card);
    });
    grid.append(fragment);

    if (emptyMsg) {
      emptyMsg.classList.toggle('is-hidden', visible.length > 0);
    }
  }

  form.addEventListener('submit', event => {
    event.preventDefault();
    applyFilters();
  });
  applyFilters();
  categorySelect.addEventListener('change', applyFilters);
  sortSelect.addEventListener('change', applyFilters);
  searchInput.addEventListener('input', applyFilters);

  grid.addEventListener('click', event => {
    const btn = event.target.closest('.js-add-cart');
    if (!btn) return;

    const card = btn.closest('.card');
    const added = addToCart({
      id: card.dataset.id,
      name: card.dataset.name,
      price: Number(card.dataset.price),
    });

    if (!added) return;
    btn.textContent = 'Добавлено';
    setTimeout(() => {
      btn.textContent = 'В корзину';
    }, 900);
  });
}

// --- Страница одного блюда ---

async function initDishPage() {
  const container = document.querySelector('#dish-detail');
  if (!container) return;

  const params = new URLSearchParams(window.location.search);
  const dishId = params.get('id');
  if (!/^[1-9][0-9]*$/.test(dishId)) {
    container.textContent = 'Блюдо не найдено.';
    return;
  }

  try {
    const res = await fetch(`/api/dishes/${encodeURIComponent(dishId)}`);
    if (!res.ok) throw new Error('Блюдо не найдено');
    const dish = await res.json();

    document.title = `${dish.name} — Бистро «Базилик»`;
    container.textContent = '';

    const media = document.createElement('div');
    media.className = 'dish-media';
    const img = document.createElement('img');
    img.src = dish.image;
    img.alt = dish.name;
    img.width = 600;
    img.height = 400;
    media.append(img);

    const info = document.createElement('div');
    info.className = 'dish-info';

    const h1 = document.createElement('h1');
    h1.textContent = dish.name;

    const price = document.createElement('p');
    price.className = 'dish-price';
    price.textContent = `${dish.price} ₽`;

    const desc = document.createElement('p');
    desc.textContent = dish.description;

    const h2 = document.createElement('h2');
    h2.textContent = 'Характеристики';

    const dl = document.createElement('dl');
    dl.className = 'specs';
    const specs = [
      ['Вес', dish.weight],
      ['Калорийность', `${dish.calories} ккал на 100 г`],
      ['Время приготовления', dish.prep_time],
    ];
    specs.forEach(([label, val]) => {
      const dt = document.createElement('dt');
      dt.textContent = label;
      const dd = document.createElement('dd');
      dd.textContent = val;
      dl.append(dt, dd);
    });

    const addBtn = document.createElement('button');
    addBtn.type = 'button';
    addBtn.className = 'btn btn-primary';
    addBtn.textContent = 'Добавить в корзину';
    addBtn.addEventListener('click', () => {
      const added = addToCart({ id: dish.id, name: dish.name, price: dish.price });
      if (!added) return;
      addBtn.textContent = 'Добавлено в корзину';
      setTimeout(() => {
        addBtn.textContent = 'Добавить в корзину';
      }, 900);
    });

    info.append(h1, price, desc, h2, dl, addBtn);
    container.append(media, info);
  } catch {
    container.textContent = 'Блюдо не найдено или сервер недоступен.';
  }
}

// --- Страница заказа: рендер корзины и отправка на сервер ---

function renderCart() {
  const list = document.querySelector('#cart-list');
  const emptyMsg = document.querySelector('#cart-empty');
  const summary = document.querySelector('#cart-summary');
  const totalEl = document.querySelector('#cart-total');
  if (!list) return;

  const cart = getCart();
  list.textContent = '';

  if (cart.length === 0) {
    emptyMsg.classList.remove('is-hidden');
    summary.classList.add('is-hidden');
    return;
  }

  emptyMsg.classList.add('is-hidden');
  summary.classList.remove('is-hidden');

  const fragment = document.createDocumentFragment();
  let total = 0;

  cart.forEach(item => {
    total += item.price * item.qty;

    const li = document.createElement('li');
    li.className = 'order-item';
    li.dataset.id = String(item.id);

    const info = document.createElement('div');
    const title = document.createElement('strong');
    title.textContent = item.name;
    const sub = document.createElement('p');
    sub.className = 'muted';
    sub.textContent = `${item.price} ₽ × ${item.qty} шт.`;
    info.append(title, sub);

    const controls = document.createElement('div');
    controls.className = 'qty-controls';

    const decBtn = document.createElement('button');
    decBtn.type = 'button';
    decBtn.className = 'btn btn-outline btn-small js-qty-dec';
    decBtn.textContent = '−';
    decBtn.setAttribute('aria-label', `Уменьшить количество ${item.name}`);

    const incBtn = document.createElement('button');
    incBtn.type = 'button';
    incBtn.className = 'btn btn-outline btn-small js-qty-inc';
    incBtn.disabled = item.qty >= MAX_QTY;
    incBtn.textContent = '+';
    incBtn.setAttribute('aria-label', `Увеличить количество ${item.name}`);

    const sumEl = document.createElement('strong');
    sumEl.textContent = `${item.price * item.qty} ₽`;

    controls.append(decBtn, incBtn, sumEl);
    li.append(info, controls);
    fragment.append(li);
  });

  list.append(fragment);
  totalEl.textContent = `${total} ₽`;
}

function initOrderPage() {
  const list = document.querySelector('#cart-list');
  const form = document.querySelector('#order-form');
  const statusBox = document.querySelector('#order-status');
  if (!list || !form) return;

  const delivery = form.elements.delivery_time;
  async function loadSlots() {
    try {
      const res = await fetch('/api/schedule');
      if (!res.ok) throw new Error();
      const { slots } = await res.json();
      const previous = delivery.value;
      delivery.replaceChildren(...slots.map(slot =>
        new Option(slot === 'asap' ? 'Как можно быстрее' : 'К ' + slot, slot)));
      if (!slots.length) delivery.add(new Option('На сегодня доставка закрыта', ''));
      if (slots.includes(previous)) delivery.value = previous;
      delivery.disabled = !slots.length;
      form.querySelector('[type="submit"]').disabled = !slots.length;
    } catch {
      delivery.replaceChildren(new Option('Обновите страницу для загрузки времени', ''));
      delivery.disabled = true;
    }
  }
  loadSlots();
  renderCart();

  list.addEventListener('click', event => {
    const itemEl = event.target.closest('.order-item');
    if (!itemEl) return;

    const id = Number(itemEl.dataset.id);
    const cart = getCart();
    const entry = cart.find(item => Number(item.id) === id);
    if (!entry) return;

    if (event.target.closest('.js-qty-inc')) {
      if (entry.qty >= MAX_QTY) return;
      entry.qty += 1;
    } else if (event.target.closest('.js-qty-dec')) {
      entry.qty -= 1;
    } else {
      return;
    }

    saveCart(cart.filter(item => item.qty > 0));
    renderCart();
  });

  bindValidation(form, async () => {
    const cart = getCart();
    if (cart.length === 0) {
      showFormStatus(statusBox, 'Добавьте хотя бы одно блюдо в корзину перед оформлением.', true);
      return;
    }

    if (!delivery.value) {
      await loadSlots();
      showFormStatus(statusBox, 'Проверьте доступное время доставки.', true);
      return;
    }
    const data = new FormData(form);
    const payload = {
      customer_name: data.get('name'),
      phone: data.get('phone'),
      address: data.get('address'),
      delivery_time: data.get('delivery_time'),
      comment: data.get('comment') ?? '',
      items: cart.map(item => ({ dish_id: Number(item.id), quantity: item.qty, price: item.price })),
    };

    try {
      const res = await fetch('/api/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (res.status === 409) {
        const catalog = await fetch('/api/dishes');
        if (!catalog.ok) throw new Error();
        const prices = new Map((await catalog.json()).map(dish => [dish.id, dish.price]));
        saveCart(getCart().map(item => ({ ...item, price: prices.get(item.id) ?? item.price })));
        renderCart();
        showFormStatus(statusBox, 'Цены изменились. Проверьте обновлённую сумму и подтвердите заказ ещё раз.', true);
        return;
      }
      if (res.status === 400) await loadSlots();
      if (res.status === 401) {
        showFormStatus(statusBox, 'Для оформления заказа войдите в аккаунт на странице «Кабинет».', true);
        return;
      }

      const body = await res.json();
      if (!res.ok) {
        showFormStatus(statusBox, typeof body.detail === 'string' ? body.detail : 'Ошибка при оформлении заказа.', true);
        return;
      }

      showFormStatus(
        statusBox,
        `Заказ №${body.id} оформлен (${body.total_price} ₽). Статус можно отслеживать в личном кабинете.`,
        false
      );
      form.reset();
      saveCart([]);
      renderCart();
    } catch {
      showFormStatus(statusBox, 'Нет связи с сервером. Попробуйте позже.', true);
    }
  });
}

// --- Личный кабинет и авторизация ---

async function updateNavAuth() {
  const navLink = document.querySelector('#nav-account');
  if (!navLink) return;

  try {
    const res = await fetch('/api/me');
    if (res.ok) {
      const user = await res.json();
      navLink.textContent = user.name;
    }
  } catch {
    // Оставляем стандартный текст "Кабинет"
  }
}

async function loadMyOrders() {
  const container = document.querySelector('#orders-container');
  const emptyMsg = document.querySelector('#orders-empty');
  if (!container) return;

  container.textContent = 'Загружаем заказы...';
  try {
    const res = await fetch('/api/orders/my');
    if (!res.ok) throw new Error('Ошибка загрузки');
    const orders = await res.json();

    container.textContent = '';
    if (orders.length === 0) {
      emptyMsg.classList.remove('is-hidden');
      return;
    }

    emptyMsg.classList.add('is-hidden');
    const fragment = document.createDocumentFragment();

    orders.forEach(order => {
      const card = document.createElement('article');
      card.className = 'order-card';

      const head = document.createElement('div');
      head.className = 'order-card-head';

      const title = document.createElement('strong');
      title.textContent = `Заказ №${order.id} от ${order.created_at}`;

      const badge = document.createElement('span');
      badge.className = 'status-badge';
      badge.textContent = order.status;
      head.append(title, badge);

      const addr = document.createElement('p');
      addr.className = 'muted';
      addr.textContent = `Адрес: ${order.address}`;

      const ul = document.createElement('ul');
      order.items.forEach(item => {
        const li = document.createElement('li');
        li.textContent = `${item.name} — ${item.quantity} шт. (${item.price * item.quantity} ₽)`;
        ul.append(li);
      });

      const total = document.createElement('strong');
      total.textContent = `Итого: ${order.total_price} ₽`;

      card.append(head, addr, ul, total);
      if (order.status === 'Готовится') {
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'btn btn-outline btn-small';
        cancel.textContent = 'Отменить заказ';
        cancel.onclick = async () => {
          cancel.disabled = true;
          try {
            await post('/api/orders/' + order.id + '/cancel');
          } catch (error) {
            alert(error.message);
          }
          await loadMyOrders();
        };
        card.append(cancel);
      }
      fragment.append(card);
    });

    container.append(fragment);
  } catch {
    container.textContent = 'Не удалось загрузить историю заказов.';
  }
}
async function post(path, payload) {
  let res;
  try {
    res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new Error('Нет связи с сервером.');
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Проверьте заполнение полей.');
  }
}

async function loadReservations() {
  const box = document.querySelector('#reservations');
  box.textContent = 'Загружаем брони…';
  try {
    const res = await fetch('/api/reservations/my');
    if (!res.ok) throw new Error();
    const rows = await res.json();
    box.textContent = rows.length ? '' : 'У вас пока нет броней.';
    for (const row of rows) {
      const card = document.createElement('article');
      card.className = 'order-card';
      card.textContent = row.day.split('-').reverse().join('.') + ' в ' + row.slot + ' · Гостей: ' + row.guests;
      box.append(card);
    }
  } catch {
    box.textContent = 'Не удалось загрузить брони.';
  }
}

async function initAccountPage() {
  const authSection = document.querySelector('#auth-section');
  const profileSection = document.querySelector('#profile-section');
  if (!authSection || !profileSection) return;

  async function refreshState() {
    try {
      const res = await fetch('/api/me');
      if (res.ok) {
        const user = await res.json();
        authSection.classList.add('is-hidden');
        profileSection.classList.remove('is-hidden');
        document.querySelector('#profile-name').textContent = user.name;
        document.querySelector('#profile-email').textContent = user.email;
        updateNavAuth();
        loadMyOrders();
        loadReservations();
      } else {
        profileSection.classList.add('is-hidden');
        authSection.classList.remove('is-hidden');
      }
    } catch {
      authSection.classList.remove('is-hidden');
    }
  }

  const loginForm = document.querySelector('#login-form');
  const loginStatus = document.querySelector('#login-status');
  bindValidation(loginForm, async () => {
    const data = new FormData(loginForm);
    try {
      const res = await fetch('/api/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: data.get('email'), password: data.get('password') }),
      });
      const body = await res.json();
      if (!res.ok) {
        showFormStatus(loginStatus, typeof body.detail === 'string' ? body.detail : 'Ошибка входа', true);
        return;
      }
      loginForm.reset();
      refreshState();
    } catch {
      showFormStatus(loginStatus, 'Нет связи с сервером.', true);
    }
  });

  const regForm = document.querySelector('#register-form');
  const regStatus = document.querySelector('#reg-status');
  bindValidation(regForm, async () => {
    const data = new FormData(regForm);
    try {
      const res = await fetch('/api/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: data.get('name'),
          email: data.get('email'),
          password: data.get('password'),
        }),
      });
      const body = await res.json();
      if (!res.ok) {
        showFormStatus(regStatus, typeof body.detail === 'string' ? body.detail : 'Ошибка регистрации', true);
        return;
      }
      regForm.reset();
      refreshState();
    } catch {
      showFormStatus(regStatus, 'Нет связи с сервером.', true);
    }
  });

  const reservation = document.querySelector('#reservation-form');
  fetch('/api/schedule').then(res => res.json()).then(({ day }) => {
    reservation.elements.day.min = day;
  }).catch(() => {}); // Сервер также проверяет дату при отправке.
  bindValidation(reservation, async () => {
    const status = document.querySelector('#reservation-status');
    const data = Object.fromEntries(new FormData(reservation));
    data.guests = Number(data.guests);
    try {
      await post('/api/reservations', data);
      reservation.reset();
      showFormStatus(status, 'Столик забронирован.', false);
      await loadReservations();
    } catch (error) {
      showFormStatus(status, error.message, true);
    }
  });

  async function endSession(path, data) {
    try {
      await post(path, data);
      localStorage.removeItem(CART_KEY);
      if (data) alert('Пароль изменён. Войдите заново.');
      location.reload();
    } catch (error) {
      showFormStatus(document.querySelector('#password-status'), error.message, true);
    }
  }
  const password = document.querySelector('#password-form');
  bindValidation(password, () => endSession('/api/password', Object.fromEntries(new FormData(password))));
  document.querySelector('#logout-btn').onclick = () => endSession('/api/logout');
  document.querySelector('#logout-all').onclick = () => endSession('/api/logout-all');
  refreshState();
}

// --- Валидация форм ---

function showFieldError(field, message) {
  const errEl = document.querySelector(`#err-${field.id}`);
  field.classList.add('is-error');
  field.setAttribute('aria-invalid', 'true');
  if (errEl) errEl.textContent = message;
}

function clearFieldError(field) {
  const errEl = document.querySelector(`#err-${field.id}`);
  field.classList.remove('is-error');
  field.removeAttribute('aria-invalid');
  if (errEl) errEl.textContent = '';
}

function validateField(field) {
  const value = field.value.trim();
  if (field.required && (!value || value.length < field.minLength)) {
    showFieldError(field, value ? 'Минимум символов: ' + field.minLength : 'Заполните это поле');
    return false;
  }
  if (field.type === 'tel' && (!/^[+]?[0-9 ()-]+$/.test(value) || !/^\d{10,15}$/.test(value.replace(/\D/g, '')))) {
    showFieldError(field, 'Укажите телефон с 10–15 цифрами');
    return false;
  }
  if (field.validity.valid) {
    clearFieldError(field);
    return true;
  }

  if (field.validity.valueMissing) {
    showFieldError(field, 'Заполните это поле');
  } else if (field.validity.typeMismatch) {
    showFieldError(field, 'Проверьте формат адреса почты');
  } else if (field.validity.tooShort) {
    showFieldError(field, `Минимум символов: ${field.minLength}`);
  } else if (field.validity.patternMismatch) {
    showFieldError(field, 'Укажите корректный номер телефона');
  } else {
    showFieldError(field, 'Некорректное значение');
  }
  return false;
}

function showFormStatus(box, text, isError) {
  if (!box) return;
  box.textContent = text;
  box.classList.remove('is-hidden', 'is-error', 'is-success');
  box.classList.add(isError ? 'is-error' : 'is-success');
}

function bindValidation(form, onValid) {
  const fields = Array.from(form.querySelectorAll('input, textarea'));

  fields.forEach(field => {
    field.addEventListener('input', () => validateField(field));
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    if (submit.disabled) return;
    const results = fields.map(validateField);
    if (results.every(Boolean)) {
      submit.disabled = true;
      try {
        await onValid();
      } finally {
        submit.disabled = Boolean(form.elements.delivery_time?.disabled);
      }
    }
  });
}

function initFeedbackForm() {
  const form = document.querySelector('#feedback-form');
  const statusBox = document.querySelector('#fb-status');
  if (!form) return;

  bindValidation(form, async () => {
    try {
      await post('/api/feedback', Object.fromEntries(new FormData(form)));
      showFormStatus(statusBox, 'Спасибо! Ваше обращение сохранено.', false);
      form.reset();
    } catch (error) {
      showFormStatus(statusBox, error.message, true);
    }
  });
}

// --- Погода и оценка доставки ---

async function loadTraffic() {
  const box = document.getElementById('delivery-weather');
  if (!box) return;

  box.innerHTML = '<p class="muted">Загружаем данные о погоде для расчёта времени доставки...</p>';

  try {
    const url =
      'https://api.open-meteo.com/v1/forecast' +
      '?latitude=59.9343&longitude=30.3351' +
      '&current=temperature_2m,precipitation,wind_speed_10m' +
      '&timezone=Europe/Moscow';

    const res = await fetch(url);
    if (!res.ok) throw new Error('HTTP ' + res.status);

    const data = await res.json();
    const temp = data.current.temperature_2m;
    const precip = data.current.precipitation;
    const wind = data.current.wind_speed_10m;

    let eta = '35–45 мин';
    if (precip > 0 || wind > 10) eta = '45–60 мин';

    box.innerHTML =
      `<p>Погода в Санкт-Петербурге: ${temp}°C, осадки: ${precip} мм, ветер: ${wind} км/ч. ` +
      `Ориентировочное время доставки: ${eta}.</p>`;
  } catch (err) {
    box.innerHTML =
      '<p class="error">Не удалось загрузить данные о погоде. ' +
      '<button type="button" id="retry-weather">Повторить</button></p>';

    const retry = document.getElementById('retry-weather');
    if (retry) retry.addEventListener('click', loadTraffic);
  }
}

window.addEventListener('storage', event => {
  if (event.key === CART_KEY) {
    updateCartBadge();
    renderCart();
  }
});

// --- Запуск ---

updateCartBadge();
updateNavAuth();
initPopular();
initMenu();
initDishPage();
initOrderPage();
initAccountPage();
initFeedbackForm();
loadTraffic();