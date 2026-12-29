import { describe, it, expect, beforeEach, vi } from 'vitest';
import { TransactionsService } from './transactions.service.js';
import { Transaction, TransactionStatus, TransactionType } from './transaction.entity.js';
import { ItemStatus } from './transaction-item.entity.js';
import { EquipmentStatus } from '../equipments/equipment.entity.js';
import { TeacherStatus } from '../teachers/teacher.entity.js';
import { BadRequestException, NotFoundException } from '@nestjs/common';

describe('TransactionsService (Offline Sync & Idempotency)', () => {
  let service: TransactionsService;
  let mockTxRepo: any;
  let mockDataSource: any;

  const teacherId = '11111111-1111-4111-8111-111111111111';
  const equipmentId = '22222222-2222-4222-8222-222222222222';
  const hallId = '33333333-3333-4333-8333-333333333333';

  beforeEach(() => {
    mockTxRepo = {
      find: vi.fn(),
      findOne: vi.fn(),
    };
    mockDataSource = {
      transaction: vi.fn(),
    };

    service = new TransactionsService(mockTxRepo, mockDataSource);
  });

  it('findAllActive returns only ACTIVE transactions', async () => {
    const activeTx = { id: 'tx-1', status: TransactionStatus.ACTIVE };
    mockTxRepo.find.mockResolvedValue([activeTx]);

    const res = await service.findAllActive();
    expect(res).toEqual([activeTx]);
    expect(mockTxRepo.find).toHaveBeenCalledWith(
      expect.objectContaining({
        where: { status: TransactionStatus.ACTIVE },
      }),
    );
  });

  it('createBorrow replays existing transaction when clientTxId matches (idempotency)', async () => {
    const existingTx = {
      teacherId,
      id: 'tx-existing',
      clientTxId: 'kiosk-tx-001',
      status: TransactionStatus.ACTIVE,
    } as Transaction;
    mockTxRepo.findOne.mockResolvedValue(existingTx);

    const res = await service.createBorrow(
      teacherId,
      [equipmentId],
      hallId,
      'kiosk-tx-001',
      '2026-11-27T10:00:00Z',
    );

    expect(res).toBe(existingTx);
    expect(mockDataSource.transaction).not.toHaveBeenCalled();
  });

  it('createBorrow persists clientTxId and backdated occurredAt timestamp', async () => {
    mockTxRepo.findOne.mockResolvedValue(null);

    const eqObj = {
      id: equipmentId,
      epc: 'EPC-MICRO-001',
      name: 'Micro #1',
      status: EquipmentStatus.AVAILABLE,
      lectureHallId: hallId,
    };

    let createdTxArg: any = null;
    let createdItemsArg: any[] = [];

    const txRepoInManager = {
      findOne: vi
        .fn()
        .mockResolvedValueOnce(null)
        .mockResolvedValueOnce(null)
        .mockImplementation(async () => ({
          id: 'saved-tx-uuid',
          ...createdTxArg,
          items: createdItemsArg,
        })),
      create: vi.fn((arg: any) => {
        createdTxArg = arg;
        return arg;
      }),
    };

    mockDataSource.transaction.mockImplementation(async (cb: any) => {
      const manager = {
        save: vi.fn(async (obj: any) => {
          if (Array.isArray(obj)) return obj;
          return { id: obj.id || 'saved-tx-uuid', ...obj };
        }),
        getRepository: vi.fn((entity: any) => {
          if (entity.name === 'Teacher') {
            return {
              findOne: vi.fn().mockResolvedValue({
                id: teacherId,
                name: 'Tuấn Minh',
                status: TeacherStatus.ACTIVE,
              }),
            };
          }
          if (entity.name === 'Transaction') {
            return txRepoInManager;
          }
          if (entity.name === 'Equipment') {
            return {
              createQueryBuilder: vi.fn().mockReturnValue({
                setLock: vi.fn().mockReturnThis(),
                where: vi.fn().mockReturnThis(),
                getOne: vi.fn().mockResolvedValue(eqObj),
              }),
            };
          }
          if (entity.name === 'TransactionItem') {
            return {
              create: vi.fn((arg: any) => {
                createdItemsArg.push(arg);
                return arg;
              }),
            };
          }
          return {};
        }),
      };
      return cb(manager);
    });

    const occurredAt = '2026-11-27T08:15:30.000Z';
    const res = await service.createBorrow(teacherId, [equipmentId], hallId, 'cid-123', occurredAt);

    expect(createdTxArg.clientTxId).toBe('cid-123');
    expect(createdTxArg.createdAt).toEqual(new Date(occurredAt));
    expect(createdTxArg.type).toBe(TransactionType.BORROW);
    expect(createdItemsArg[0].scannedAt).toEqual(new Date(occurredAt));
    expect(eqObj.status).toBe(EquipmentStatus.BORROWED);
    expect(res.id).toBe('saved-tx-uuid');
  });

  it('processReturn replays completed transaction when returnClientTxId matches', async () => {
    const completedTx = {
      teacherId,
      id: 'tx-done',
      returnClientTxId: 'ret-001',
      status: TransactionStatus.COMPLETED,
    } as Transaction;
    mockTxRepo.findOne.mockResolvedValue(completedTx);

    const res = await service.processReturn(
      teacherId,
      ['EPC-MICRO-001'],
      'ret-001',
      '2026-11-27T09:00:00Z',
    );

    expect(res).toBe(completedTx);
    expect(mockDataSource.transaction).not.toHaveBeenCalled();
  });

  it('processReturn saves returnClientTxId and offline occurredAt as completedAt', async () => {
    mockTxRepo.findOne.mockResolvedValue(null);

    const eqObj = {
      id: equipmentId,
      epc: 'EPC-MICRO-001',
      status: EquipmentStatus.BORROWED,
    };
    const activeTx: any = {
      id: 'tx-active',
      teacherId,
      status: TransactionStatus.ACTIVE,
      items: [
        {
          id: 'item-1',
          equipmentId,
          itemStatus: ItemStatus.BORROWED,
          equipment: eqObj,
        },
      ],
    };

    mockDataSource.transaction.mockImplementation(async (cb: any) => {
      const manager = {
        save: vi.fn(async (obj: any) => obj),
        getRepository: vi.fn((entity: any) => {
          if (entity.name === 'Transaction') {
            return {
              findOne: vi.fn().mockResolvedValueOnce(activeTx).mockResolvedValueOnce(null).mockResolvedValue(activeTx),
            };
          }
          if (entity.name === 'Equipment') {
            return {
              findOneBy: vi.fn().mockResolvedValue(eqObj),
            };
          }
          return {};
        }),
      };
      return cb(manager);
    });

    const returnedAt = '2026-11-27T09:45:00.000Z';
    const res = await service.processReturn(teacherId, ['EPC-MICRO-001'], 'ret-cid-99', returnedAt);

    expect(res.status).toBe(TransactionStatus.COMPLETED);
    expect(res.returnClientTxId).toBe('ret-cid-99');
    expect(res.completedAt).toEqual(new Date(returnedAt));
    expect(eqObj.status).toBe(EquipmentStatus.AVAILABLE);
    expect(activeTx.items[0].itemStatus).toBe(ItemStatus.RETURNED);
  });

  it('processReturn atomically handles returned, damaged, lost incidents, and missing items', async () => {
    mockTxRepo.findOne.mockResolvedValue(null);

    const eqReturned = {
      id: 'eq-ret',
      epc: 'EPC-RET-1',
      status: EquipmentStatus.BORROWED,
      reportedBy: 'Old',
      reportedAt: new Date('2026-01-01T00:00:00Z'),
      reportReason: 'Old reason',
    };
    const eqDamaged = {
      id: 'eq-dmg',
      epc: 'EPC-DMG-1',
      status: EquipmentStatus.BORROWED,
      reportedBy: null as string | null,
      reportedAt: null as Date | null,
      reportReason: null as string | null,
    };
    const eqLost = {
      id: 'eq-lst',
      epc: 'EPC-LST-1',
      status: EquipmentStatus.BORROWED,
      reportedBy: null as string | null,
      reportedAt: null as Date | null,
      reportReason: null as string | null,
    };
    const eqMissing = {
      id: 'eq-mis',
      epc: 'EPC-MIS-1',
      status: EquipmentStatus.BORROWED,
      reportedBy: null as string | null,
      reportedAt: null as Date | null,
      reportReason: null as string | null,
    };
    const eqMap: Record<string, any> = {
      'eq-ret': eqReturned,
      'eq-dmg': eqDamaged,
      'eq-lst': eqLost,
      'eq-mis': eqMissing,
    };

    const activeTx: any = {
      id: 'tx-atomic',
      teacherId,
      teacher: { id: teacherId, name: 'Tuấn Minh', employeeCode: 'GV001' },
      status: TransactionStatus.ACTIVE,
      items: [
        { id: 'i1', equipmentId: 'eq-ret', itemStatus: ItemStatus.BORROWED, equipment: eqReturned },
        { id: 'i2', equipmentId: 'eq-dmg', itemStatus: ItemStatus.BORROWED, equipment: eqDamaged },
        { id: 'i3', equipmentId: 'eq-lst', itemStatus: ItemStatus.BORROWED, equipment: eqLost },
        { id: 'i4', equipmentId: 'eq-mis', itemStatus: ItemStatus.BORROWED, equipment: eqMissing },
      ],
    };

    const savedIncidents: any[] = [];
    mockDataSource.transaction.mockImplementation(async (cb: any) => {
      const manager = {
        save: vi.fn(async (obj: any) => {
          if (obj && obj.incidentType) {
            savedIncidents.push(obj);
          }
          return obj;
        }),
        getRepository: vi.fn((entity: any) => {
          if (entity.name === 'Transaction') {
            return { findOne: vi.fn().mockResolvedValueOnce(activeTx).mockResolvedValueOnce(null).mockResolvedValue(activeTx) };
          }
          if (entity.name === 'Equipment') {
            return { findOneBy: vi.fn(async ({ id }: { id: string }) => eqMap[id] ?? null) };
          }
          if (entity.name === 'EquipmentIncident') {
            return { create: vi.fn((arg: any) => ({ ...arg })) };
          }
          return {};
        }),
      };
      return cb(manager);
    });

    const returnedAt = '2026-12-21T10:00:00.000Z';
    const res = await service.processReturn(
      teacherId,
      ['epc-ret-1'],
      'ret-atomic-1',
      returnedAt,
      [
        { epc: 'epc-dmg-1', status: EquipmentStatus.DAMAGED, reason: 'Hỏng mic' },
        { epc: 'EPC-LST-1', status: EquipmentStatus.LOST, reportedBy: 'Thầy Minh (GV001)' },
      ],
    );

    expect(res.status).toBe(TransactionStatus.COMPLETED);
    expect(activeTx.items[0].itemStatus).toBe(ItemStatus.RETURNED);
    expect(eqReturned.status).toBe(EquipmentStatus.AVAILABLE);
    expect(eqReturned.reportedBy).toBeNull();
    expect(eqReturned.reportedAt).toBeNull();
    expect(eqReturned.reportReason).toBeNull();

    expect(activeTx.items[1].itemStatus).toBe(ItemStatus.DAMAGED);
    expect(eqDamaged.status).toBe(EquipmentStatus.DAMAGED);
    expect(eqDamaged.reportedBy).toBe('Tuấn Minh (GV001)');
    expect(eqDamaged.reportedAt).toEqual(new Date(returnedAt));
    expect(eqDamaged.reportReason).toBe('Hỏng mic');

    expect(activeTx.items[2].itemStatus).toBe(ItemStatus.LOST);
    expect(eqLost.status).toBe(EquipmentStatus.LOST);
    expect(eqLost.reportedBy).toBe('Thầy Minh (GV001)');
    expect(eqLost.reportedAt).toEqual(new Date(returnedAt));
    expect(eqLost.reportReason).toBe('Báo mất khi trả');

    expect(activeTx.items[3].itemStatus).toBe(ItemStatus.MISSING);
    expect(eqMissing.status).toBe(EquipmentStatus.LOST);
    expect(eqMissing.reportedBy).toBe('Tuấn Minh (GV001)');
    expect(eqMissing.reportedAt).toEqual(new Date(returnedAt));
    expect(eqMissing.reportReason).toBe('Trả thiếu thiết bị khi hoàn trả');

    expect(savedIncidents).toHaveLength(3);
    expect(savedIncidents.map((i) => i.incidentType)).toEqual(['damaged', 'lost', 'missing']);
    expect(savedIncidents.map((i) => i.equipmentId)).toEqual(['eq-dmg', 'eq-lst', 'eq-mis']);
  });

  it('processReturn rejects returning at a different lecture hall', async () => {
    mockTxRepo.findOne.mockResolvedValue(null);
    const activeTx: any = {
      id: 'tx-hall-check',
      teacherId,
      lectureHallId: hallId,
      lectureHall: { id: hallId, name: 'Giảng đường A', code: 'GDA' },
      status: TransactionStatus.ACTIVE,
      items: [],
    };
    mockDataSource.transaction.mockImplementation(async (cb: any) => {
      const manager = {
        getRepository: vi.fn(() => ({ findOne: vi.fn().mockResolvedValueOnce(activeTx).mockResolvedValueOnce(null).mockResolvedValue(activeTx) })),
      };
      return cb(manager);
    });
    await expect(
      service.processReturn(
        teacherId,
        [],
        'ret-wrong-hall',
        '2026-12-21T10:00:00.000Z',
        [],
        '44444444-4444-4444-8444-444444444444',
      ),
    ).rejects.toThrow(BadRequestException);
  });

  it('createBorrow rejects invalid teacher UUID', async () => {
    await expect(service.createBorrow('not-a-uuid', [equipmentId])).rejects.toThrow(BadRequestException);
  });

  it('processReturn throws NotFoundException when no active borrow exists', async () => {
    mockTxRepo.findOne.mockResolvedValue(null);
    mockDataSource.transaction.mockImplementation(async (cb: any) => {
      const manager = {
        getRepository: vi.fn(() => ({ findOne: vi.fn().mockResolvedValue(null) })),
      };
      return cb(manager);
    });
    await expect(service.processReturn(teacherId, ['EPC-1'], 'ret-none')).rejects.toThrow(NotFoundException);
  });
});
