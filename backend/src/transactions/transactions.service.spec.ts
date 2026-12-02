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
  let mockItemRepo: any;
  let mockDataSource: any;

  const teacherId = '11111111-1111-4111-8111-111111111111';
  const equipmentId = '22222222-2222-4222-8222-222222222222';
  const hallId = '33333333-3333-4333-8333-333333333333';

  beforeEach(() => {
    mockTxRepo = {
      find: vi.fn(),
      findOne: vi.fn(),
    };
    mockItemRepo = {};
    mockDataSource = {
      transaction: vi.fn(),
    };

    service = new TransactionsService(mockTxRepo, mockItemRepo, mockDataSource);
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
              findOne: vi.fn().mockResolvedValue(activeTx),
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
