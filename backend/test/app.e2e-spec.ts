import { Test, TestingModule } from '@nestjs/testing';
import { INestApplication } from '@nestjs/common';
import request from 'supertest';
import { randomUUID } from 'node:crypto';
import { DataSource } from 'typeorm';
import { AppModule } from './../src/app.module.js';

describe('AppController (e2e)', () => {
  let app: INestApplication;

  beforeEach(async () => {
    const moduleFixture: TestingModule = await Test.createTestingModule({
      imports: [AppModule],
    }).compile();

    app = moduleFixture.createNestApplication();
    app.setGlobalPrefix('api');
    await app.init();
  });

  it('/api/health (GET)', () => {
    return request(app.getHttpServer())
      .get('/api/health')
      .expect(200)
      .expect(({ body }) => {
        expect(body.status).toBe('ok');
      });
  });

  it('serializes borrowing and protects history against stale returns and deletion', async () => {
    const api = request(app.getHttpServer());
    const suffix = randomUUID().slice(0, 8);
    const hall = (await api.post('/api/lecture-halls')
      .send({ name: 'Test', code: suffix }).expect(201)).body;
    const teacher = (await api.post('/api/teachers')
      .send({ employeeCode: suffix, name: 'Test' }).expect(201)).body;
    const equipment = async (index: number) => (await api.post('/api/equipments')
      .send({ name: 'Test', type: 'Mic', epc: `${suffix}-${index}`.toUpperCase(), lectureHallId: hall.id })
      .expect(201)).body;
    const devices = await Promise.all([equipment(1), equipment(2)]);
    const db = app.get(DataSource);
    try {
      const borrows = await Promise.all(devices.map(eq => api.post('/api/transactions/borrow')
        .send({ teacherId: teacher.id, equipmentIds: [eq.id], clientTxId: randomUUID() })));
      expect(borrows.map(r => r.status).sort()).toEqual([201, 400]);
      const tx = borrows.find(r => r.status === 201)!.body;
      const eq = tx.items[0].equipment;
      const payload = { teacherId: teacher.id, scannedEpcList: [eq.epc], clientTxId: randomUUID() };
      await api.post('/api/transactions/return').send({ ...payload, borrowRef: randomUUID() }).expect(400);
      await api.post('/api/transactions/return').send({ ...payload, scannedEpcList: [] }).expect(400);
      await api.patch(`/api/equipments/${eq.id}`).send({ status: 'available' }).expect(400);
      const returns = await Promise.all([1, 2].map(() => api.post('/api/transactions/return')
        .send({ ...payload, borrowRef: tx.clientTxId }).expect(201)));
      expect(returns.map(r => r.body.id)).toEqual([tx.id, tx.id]);
      await api.delete(`/api/equipments/${eq.id}`).expect(400);
      const result = await api.delete(`/api/teachers/${teacher.id}`).expect(200);
      expect(result.body.action).toBe('deactivated');
      const history = await api.get(`/api/transactions/${tx.id}`).expect(200);
      expect(history.body.items).toHaveLength(1);
      expect(history.body.status).toBe('completed');
    } finally {
      await db.query('DELETE FROM transactions WHERE teacher_id = $1', [teacher.id]);
      await db.query('DELETE FROM equipments WHERE lecture_hall_id = $1', [hall.id]);
      await db.query('DELETE FROM teachers WHERE id = $1', [teacher.id]);
      await db.query('DELETE FROM lecture_halls WHERE id = $1', [hall.id]);
    }
  });

  afterEach(async () => {
    await app.close();
  });
});
