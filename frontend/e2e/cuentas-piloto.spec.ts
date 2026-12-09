import { randomUUID } from 'node:crypto';
import { expect, Page, test } from '@playwright/test';

const password = process.env.E2E_PILOT_PASSWORD;
test.skip(!password, 'Requiere el entorno temporal del piloto y sus tres cuentas sintéticas.');

async function enter(page: Page, name: string) {
  await page.goto('/login');
  await page.getByLabel('Correo de acceso').fill(name + '@example.org');
  await page.getByLabel('Contraseña', { exact: true }).fill(password!);
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
  await expect(page).toHaveURL(/\/inicio$/);
}

for (const width of [1280, 390]) {
  test('cambio de cuenta y actividades privadas a ' + width + ' px', async ({ browser, page }) => {
    await page.setViewportSize({ width, height: 844 });
    await enter(page, 'alumna');
    const teacher = await browser.newPage({ baseURL: process.env.E2E_BASE_URL });
    try {
      await enter(teacher, 'docente');
      const title = 'Actividad de aislamiento ' + randomUUID();
      await teacher.goto('/actividades');
      await teacher.getByLabel('Título', { exact: true }).fill(title);
      await teacher.getByLabel('Correo del estudiante').fill('alumna@example.org');
      await teacher.getByRole('button', { name: 'Revisar entrega' }).click();
      await teacher.getByRole('button', { name: 'Cancelar', exact: true }).click();
      const list = async () => (await (await teacher.request.get('/api/v1/practice/assignments')).json()).items;
      expect((await list()).filter((item: {title: string}) => item.title === title)).toHaveLength(0);
      await teacher.getByRole('button', { name: 'Revisar entrega' }).click();
      await teacher.getByRole('button', { name: 'Confirmar entrega' }).dblclick();
      await expect(teacher.getByText('Actividad asignada a 1 estudiante.')).toBeVisible();
      const assigned = (await list()).filter((item: {title: string}) => item.title === title);
      expect(assigned).toHaveLength(1);
      const { id, version } = assigned[0];
      await teacher.getByRole('button', { name: 'Ver seguimiento' }).click();
      await expect(teacher.getByText(title, { exact: true }).filter({ visible: true }).first()).toBeVisible();
      await page.goto('/actividades');
      await expect(page.getByText(title, { exact: true }).filter({ visible: true }).first()).toBeVisible();
      await expect(page.locator('.account-name')).toHaveText('alumna@example.org');
      await expect(page.locator('.account-name')).toBeVisible();
      await page.goto('/actividades/' + id);
      await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
      const attempt = await page.request.post('/api/v1/practice/attempts', {
        headers: { 'X-Prototipo-Client': 'web' },
        data: { id: randomUUID(), assignment_id: id, version, answers: [1, 0, 2] },
      });
      expect(attempt.ok()).toBeTruthy();
      expect((await (await page.request.get('/api/v1/practice/attempts')).json()).total).toBeGreaterThan(0);
      await page.getByRole('button', { name: 'Cerrar sesión' }).click();
      await expect(page).toHaveURL(/\/login$/);
      await page.goBack();
      await expect(page).toHaveURL(/\/login$/);
      await enter(page, 'alumno');
      await page.goto('/actividades');
      await page.reload();
      await expect(page.getByRole('heading', { name: '0 actividades' })).toBeVisible();
      await expect(page.locator('.account-name')).toHaveText('alumno@example.org');
      await expect(page.getByText(title, { exact: true })).toHaveCount(0);
      expect((await page.request.get('/api/v1/practice/assignments/' + id)).status()).toBe(404);
      expect((await (await page.request.get('/api/v1/practice/attempts')).json()).total).toBe(0);
      await page.goto('/actividades/' + id);
      await expect(page.getByRole('alert')).toContainText('La actividad no está disponible');
      await page.goto('/documentos');
      await expect(page).toHaveURL(/\/inicio$/);
      expect((await (await teacher.request.get('/api/v1/auth/me')).json()).user.rol).toBe('teacher');
    } finally {
      await teacher.context().close();
    }
  });
}

test('el paralelo revisado recibe exactamente una actividad por estudiante', async ({ page }) => {
  for (const name of ['alumna', 'alumno']) {
    await enter(page, name);
    await page.getByRole('button', { name: 'Cerrar sesión' }).click();
    await expect(page).toHaveURL(/\/login$/);
  }
  await enter(page, 'docente');
  await page.goto('/actividades');
  const title = 'Entrega grupal ' + randomUUID();
  await page.getByLabel('Título', { exact: true }).fill(title);
  await page.getByLabel('Paralelo de entrega').selectOption('G3');
  await page.getByLabel('Entregar a todo el paralelo').check();
  await page.getByRole('button', { name: 'Revisar entrega' }).click();
  const review = page.getByRole('region', { name: 'Confirmar entrega' });
  await expect(review.getByRole('listitem')).toHaveCount(2);
  const headers = { 'X-Prototipo-Client': 'web' };
  const selection = { group: 'G3', email: null };
  const recipients = await (await page.request.post('/api/v1/practice/assignments/recipients', { headers, data: selection })).json();
  const stale = await page.request.post('/api/v1/practice/assignments/deliver', { headers, data: {
    selection, recipient_ids: [recipients[0].id], activity: { id: randomUUID(), title, version: 'reglas-v1' },
  } });
  expect(stale.status()).toBe(409);
  await review.getByRole('button', { name: 'Confirmar entrega' }).dblclick();
  await expect(page.getByText('Actividad asignada a 2 estudiantes.')).toBeVisible();
  const result = await (await page.request.get('/api/v1/practice/assignments')).json();
  expect(result.items.filter((row: {title: string}) => row.title === title)
    .map((row: {student_email: string}) => row.student_email).sort()).toEqual(['alumna@example.org', 'alumno@example.org']);
});

test('materias, cuestionario e historial desde el menú del estudiante', async ({ page }) => {
  await enter(page, 'alumna');
  await expect(page.getByRole('heading', {name:'Hola, alumna'})).toBeVisible();
  const nav = page.getByRole('navigation', {name:'Navegación principal'});
  const tab = page.locator('.sidebar-tab');
  await expect(tab).toHaveAttribute('aria-expanded', 'false');
  await tab.click();
  await expect(nav).toBeVisible();
  await tab.click();
  await expect(nav).toBeHidden();
  await tab.click();
  await nav.getByRole('link', {name:'Mis materias'}).click();
  await expect(page.getByRole('heading', {name:'Aún no tienes materias habilitadas'})).toBeVisible();
  await page.route('**/api/v1/learning/courses', route => route.fulfill({json:[
    {id:'curso-a',course:'Probabilidad',teacher:'Docente A'},
    {id:'curso-b',course:'Cálculo',teacher:'Docente B'},
  ]}));
  await page.route('**/api/v1/learning/courses/curso-b/sources', route => route.fulfill({json:[{id:'doc',title:'Rectas',version_number:1}]}));
  await page.reload();
  await page.getByLabel('Materia y docente').selectOption('curso-b');
  await page.getByRole('button',{name:'Fuentes del docente'}).click();
  await expect(page.getByText('Rectas · Versión 1')).toBeVisible();
  await page.getByRole('button',{name:'Evaluaciones'}).click();
  await page.getByRole('link',{name:'Preparar un cuestionario'}).click();
  await expect(page.locator('#learn-course')).toHaveValue('curso-b');
  await expect(page.locator('#learn-type')).toHaveValue('QUIZ');
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'Menú',exact:true}).click();
  await nav.getByRole('link',{name:'Historial',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Historial de práctica',exact:true})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});
