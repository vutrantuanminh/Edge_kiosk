import { describe, it, expect, beforeEach, vi } from 'vitest';
import { EquipmentsService } from './equipments.service.js';
import { Equipment, EquipmentStatus } from './equipment.entity.js';
import { NotFoundException, ConflictException, BadRequestException } from '@nestjs/common';

describe('EquipmentsService', () => {
  let service: EquipmentsService;
  let mockEquipmentRepo: any;
  let mockDataSource: any;

  const mockEquipment: Equipment = {
    id: '11111111-2222-3333-4444-555555555555',
    epc: 'EPC-TEST-001',
    name: 'Microphone Shure',
    type: 'Microphone',
    status: EquipmentStatus.AVAILABLE,
    notes: 'Phong 101',
    lectureHallId: 'hall-gda-uuid',
    lectureHall: null as any,
    createdByManagerId: null,
    createdByManager: null,
    createdAt: new Date(),
    updatedAt: new Date(),
    transactionItems: [],
  };

  let currentEquipment: Equipment;

  beforeEach(() => {
    currentEquipment = {
      id: '11111111-2222-3333-4444-555555555555',
      epc: 'EPC-TEST-001',
      name: 'Microphone Shure',
      type: 'Microphone',
      status: EquipmentStatus.AVAILABLE,
      notes: 'Phong 101',
      lectureHallId: 'hall-gda-uuid',
      lectureHall: null as any,
      createdByManagerId: null,
      createdByManager: null,
      createdAt: new Date(),
      updatedAt: new Date(),
      transactionItems: [],
    };

    mockEquipmentRepo = {
      find: vi.fn(),
      findOneBy: vi.fn(),
      findOne: vi.fn((opts) => mockEquipmentRepo.findOneBy(opts?.where || opts)),
      create: vi.fn((dto) => ({ ...currentEquipment, ...dto })),
      save: vi.fn((entity) => Promise.resolve({ ...entity })),
      delete: vi.fn().mockResolvedValue({ affected: 1 }),
      createQueryBuilder: vi.fn(),
    };

    mockDataSource = {
      getRepository: vi.fn((entity) => {
        return {
          findOne: vi.fn().mockResolvedValue({ id: 'hall-gda-uuid', code: 'GDA' }),
        };
      }),
      transaction: vi.fn(async (cb) => {
        const mockManager = {
          save: vi.fn((e) => Promise.resolve(e)),
          getRepository: vi.fn((entity) => {
            if (entity.name === 'Equipment') {
              return {
                delete: vi.fn().mockResolvedValue({ affected: 1 }),
                save: vi.fn((e) => Promise.resolve(e)),
                createQueryBuilder: vi.fn().mockReturnValue({
                  setLock: vi.fn().mockReturnThis(),
                  where: vi.fn().mockReturnThis(),
                  getOne: vi.fn().mockResolvedValue({ ...currentEquipment }),
                }),
              };
            }
            return {
              delete: vi.fn().mockResolvedValue({ affected: 0 }),
            };
          }),
        };
        return cb(mockManager);
      }),
    };

    service = new EquipmentsService(mockEquipmentRepo, mockDataSource);
  });

  describe('findAll', () => {
    it('should return list of equipments', async () => {
      const qb = {
        leftJoinAndSelect: vi.fn().mockReturnThis(),
        andWhere: vi.fn().mockReturnThis(),
        orderBy: vi.fn().mockReturnThis(),
        getMany: vi.fn().mockResolvedValue([mockEquipment]),
      };
      mockEquipmentRepo.createQueryBuilder.mockReturnValue(qb);

      const result = await service.findAll();
      expect(result).toEqual([mockEquipment]);
      expect(qb.orderBy).toHaveBeenCalledWith('e.createdAt', 'DESC');
    });

    it('should apply search, type, and status filters', async () => {
      const qb = {
        leftJoinAndSelect: vi.fn().mockReturnThis(),
        andWhere: vi.fn().mockReturnThis(),
        orderBy: vi.fn().mockReturnThis(),
        getMany: vi.fn().mockResolvedValue([mockEquipment]),
      };
      mockEquipmentRepo.createQueryBuilder.mockReturnValue(qb);

      await service.findAll({
        search: 'micro',
        type: 'Microphone',
        status: EquipmentStatus.AVAILABLE,
      });

      expect(qb.andWhere).toHaveBeenCalledTimes(3);
    });
  });

  describe('findById', () => {
    it('should return equipment when found', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(mockEquipment);
      const result = await service.findById(mockEquipment.id);
      expect(result).toEqual(mockEquipment);
    });

    it('should throw NotFoundException when not found', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(null);
      await expect(service.findById('non-existent-id')).rejects.toThrow(NotFoundException);
    });
  });

  describe('findByEpc', () => {
    it('should return equipment when epc exists', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(mockEquipment);
      const result = await service.findByEpc('EPC-TEST-001');
      expect(result).toEqual(mockEquipment);
    });

    it('should throw NotFoundException when epc not found', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(null);
      await expect(service.findByEpc('NOT-FOUND')).rejects.toThrow(NotFoundException);
    });
  });

  describe('create', () => {
    it('should create and return equipment when epc is unique', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(null);
      const dto = {
        epc: 'EPC-TEST-002',
        name: 'Cable HDMI 2.0',
        type: 'HDMI',
      };
      const result = await service.create(dto);
      expect(result.epc).toBe(dto.epc);
      expect(result.name).toBe(dto.name);
      expect(mockEquipmentRepo.save).toHaveBeenCalled();
    });

    it('should return existing equipment idempotently when dto.id already exists', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValueOnce(mockEquipment);
      const result = await service.create({
        id: mockEquipment.id,
        epc: mockEquipment.epc,
        name: mockEquipment.name,
        type: mockEquipment.type,
      });
      expect(result).toEqual(mockEquipment);
      expect(mockEquipmentRepo.save).not.toHaveBeenCalled();
    });

    it('should throw ConflictException when epc already registered', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(mockEquipment);
      const dto = {
        epc: 'EPC-TEST-001',
        name: 'Another item',
        type: 'Misc',
      };
      await expect(service.create(dto)).rejects.toThrow(ConflictException);
    });
  });

  describe('update', () => {
    it('should update equipment fields', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(currentEquipment);
      const result = await service.update(currentEquipment.id, {
        name: 'New Name',
        type: 'New Type',
        notes: 'New Notes',
        status: EquipmentStatus.DAMAGED,
      });

      expect(result.name).toBe('New Name');
      expect(result.type).toBe('New Type');
      expect(result.notes).toBe('New Notes');
      expect(result.status).toBe(EquipmentStatus.DAMAGED);
    });

    it('should throw ConflictException if new epc is taken', async () => {
      mockEquipmentRepo.findOneBy
        .mockResolvedValueOnce(currentEquipment) // First call: findById
        .mockResolvedValueOnce({ id: 'other-id', epc: 'TAKEN-EPC' }); // Second call: check if epc exists

      await expect(
        service.update(currentEquipment.id, { epc: 'TAKEN-EPC' }),
      ).rejects.toThrow(ConflictException);
    });
  });

  describe('remove', () => {
    it('should remove equipment and its items in transaction', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(mockEquipment);
      await expect(service.remove(mockEquipment.id)).resolves.not.toThrow();
      expect(mockDataSource.transaction).toHaveBeenCalled();
    });

    it('should throw NotFoundException if equipment does not exist', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(null);
      await expect(service.remove('non-existent-id')).rejects.toThrow(NotFoundException);
    });
  });

  describe('changeStatus', () => {
    it('should transition status if current status is allowed', async () => {
      const result = await service.changeStatus(
        mockEquipment.id,
        EquipmentStatus.BORROWED,
        [EquipmentStatus.AVAILABLE],
      );
      expect(result.status).toBe(EquipmentStatus.BORROWED);
    });

    it('should throw BadRequestException if current status is not in allowedFrom', async () => {
      currentEquipment.status = EquipmentStatus.BORROWED;
      await expect(
        service.changeStatus(mockEquipment.id, EquipmentStatus.BORROWED, [
          EquipmentStatus.AVAILABLE,
        ]),
      ).rejects.toThrow(BadRequestException);
    });
  });
});
