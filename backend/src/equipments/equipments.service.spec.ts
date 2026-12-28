import { describe, it, expect, beforeEach, vi } from 'vitest';
import { EquipmentsService } from './equipments.service.js';
import { Equipment, EquipmentStatus } from './equipment.entity.js';
import { IncidentStatus, IncidentType } from './equipment-incident.entity.js';
import { NotFoundException, ConflictException, BadRequestException } from '@nestjs/common';

describe('EquipmentsService', () => {
  let service: EquipmentsService;
  let mockEquipmentRepo: any;
  let mockIncidentRepo: any;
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

    mockIncidentRepo = {
      find: vi.fn().mockResolvedValue([]),
      create: vi.fn((arg: any) => ({ ...arg })),
      save: vi.fn(async (arg: any) => ({ id: 'inc-1', ...arg })),
      update: vi.fn().mockResolvedValue({ affected: 1 }),
    };

    service = new EquipmentsService(mockEquipmentRepo, mockDataSource, mockIncidentRepo);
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

    it('should update incident fields and clear them when returning to AVAILABLE', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue(currentEquipment);
      const reportTime = '2026-12-21T09:00:00.000Z';

      const damaged = await service.update(currentEquipment.id, {
        status: EquipmentStatus.DAMAGED,
        reportedBy: 'Nguyễn Văn A (GV001)',
        reportedAt: reportTime,
        reportReason: 'Báo hỏng khi trả',
        room: null,
      });

      expect(damaged.status).toBe(EquipmentStatus.DAMAGED);
      expect(damaged.reportedBy).toBe('Nguyễn Văn A (GV001)');
      expect(damaged.reportedAt).toEqual(new Date(reportTime));
      expect(damaged.reportReason).toBe('Báo hỏng khi trả');
      expect(damaged.room).toBeNull();
      expect(mockIncidentRepo.create).toHaveBeenCalledWith(
        expect.objectContaining({
          equipmentId: currentEquipment.id,
          incidentType: IncidentType.DAMAGED,
          status: IncidentStatus.OPEN,
          reportedBy: 'Nguyễn Văn A (GV001)',
          reason: 'Báo hỏng khi trả',
        }),
      );
      expect(mockIncidentRepo.save).toHaveBeenCalled();

      currentEquipment.status = EquipmentStatus.DAMAGED;
      const resolved = await service.update(currentEquipment.id, {
        status: EquipmentStatus.AVAILABLE,
      });

      expect(resolved.status).toBe(EquipmentStatus.AVAILABLE);
      expect(resolved.reportedBy).toBeNull();
      expect(resolved.reportedAt).toBeNull();
      expect(resolved.reportReason).toBeNull();
      expect(mockIncidentRepo.update).toHaveBeenCalledWith(
        { equipmentId: currentEquipment.id, status: IncidentStatus.OPEN },
        expect.objectContaining({ status: IncidentStatus.RESOLVED }),
      );
    });

    it('should return incident history via findAllIncidents', async () => {
      const incidents = [{ id: 'inc-1', incidentType: IncidentType.DAMAGED, status: IncidentStatus.OPEN }];
      mockIncidentRepo.find.mockResolvedValue(incidents);
      const res = await service.findAllIncidents(IncidentStatus.OPEN);
      expect(res).toEqual(incidents);
      expect(mockIncidentRepo.find).toHaveBeenCalledWith(
        expect.objectContaining({ where: { status: IncidentStatus.OPEN } }),
      );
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

    it('should throw BadRequestException when trying to remove a BORROWED equipment', async () => {
      mockEquipmentRepo.findOneBy.mockResolvedValue({
        ...mockEquipment,
        status: EquipmentStatus.BORROWED,
      });
      await expect(service.remove(mockEquipment.id)).rejects.toThrow(BadRequestException);
      expect(mockDataSource.transaction).not.toHaveBeenCalled();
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
