import { describe, it, expect, beforeEach, vi } from 'vitest';
import { TeachersService } from './teachers.service.js';
import { Teacher, TeacherRole, TeacherStatus } from './teacher.entity.js';
import { NotFoundException, ConflictException, BadRequestException } from '@nestjs/common';

describe('TeachersService', () => {
  let service: TeachersService;
  let mockTeacherRepo: any;
  let mockTxRepo: any;

  const mockTeacher: Teacher = {
    id: '11111111-2222-3333-4444-555555555555',
    employeeCode: 'GV999',
    name: 'Nguyễn Văn Test',
    department: 'CNTT',
    createdByManagerId: null,
    createdByManager: null,
    role: TeacherRole.TEACHER,
    status: TeacherStatus.ACTIVE,
    embeddingPath: null,
    createdAt: new Date(),
    updatedAt: new Date(),
    transactions: [],
  };

  beforeEach(() => {
    mockTeacherRepo = {
      find: vi.fn(),
      findOneBy: vi.fn(),
      findOne: vi.fn((opts) => mockTeacherRepo.findOneBy(opts?.where || opts)),
      create: vi.fn((dto) => ({ ...mockTeacher, ...dto })),
      save: vi.fn((entity) => Promise.resolve(entity)),
      remove: vi.fn((entity) => Promise.resolve(entity)),
      createQueryBuilder: vi.fn(),
    };

    mockTxRepo = {
      count: vi.fn(),
    };

    service = new TeachersService(mockTeacherRepo, mockTxRepo);
  });

  describe('findById', () => {
    it('should return teacher when found', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue(mockTeacher);
      const result = await service.findById(mockTeacher.id);
      expect(result).toEqual(mockTeacher);
    });

    it('should throw NotFoundException when teacher not found', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue(null);
      await expect(service.findById('non-existent-id')).rejects.toThrow(
        NotFoundException,
      );
    });
  });

  describe('findByEmployeeCode', () => {
    it('should return teacher when code matches', async () => {
      const qb = {
        leftJoinAndSelect: vi.fn().mockReturnThis(),
        where: vi.fn().mockReturnThis(),
        getOne: vi.fn().mockResolvedValue(mockTeacher),
      };
      mockTeacherRepo.createQueryBuilder.mockReturnValue(qb);

      const result = await service.findByEmployeeCode('gv999');
      expect(result).toEqual(mockTeacher);
      expect(qb.where).toHaveBeenCalledWith(
        'LOWER(teacher.employeeCode) = :code',
        { code: 'gv999' },
      );
    });

    it('should throw NotFoundException if code not found', async () => {
      const qb = {
        leftJoinAndSelect: vi.fn().mockReturnThis(),
        where: vi.fn().mockReturnThis(),
        getOne: vi.fn().mockResolvedValue(null),
      };
      mockTeacherRepo.createQueryBuilder.mockReturnValue(qb);

      await expect(service.findByEmployeeCode('NOT_FOUND')).rejects.toThrow(
        NotFoundException,
      );
    });
  });

  describe('create', () => {
    it('should successfully create a new teacher', async () => {
      const qb = {
        where: vi.fn().mockReturnThis(),
        getOne: vi.fn().mockResolvedValue(null),
      };
      mockTeacherRepo.createQueryBuilder.mockReturnValue(qb);

      const dto = {
        employeeCode: 'GV888',
        name: 'Trần Thị Mới',
        role: TeacherRole.TEACHER,
      };

      const result = await service.create(dto);
      expect(result.employeeCode).toBe('GV888');
      expect(result.name).toBe('Trần Thị Mới');
      expect(mockTeacherRepo.save).toHaveBeenCalled();
    });

    it('should throw ConflictException if employeeCode already exists', async () => {
      const qb = {
        where: vi.fn().mockReturnThis(),
        getOne: vi.fn().mockResolvedValue(mockTeacher),
      };
      mockTeacherRepo.createQueryBuilder.mockReturnValue(qb);

      await expect(
        service.create({
          employeeCode: 'GV999',
          name: 'Trùng Mã',
        }),
      ).rejects.toThrow(ConflictException);
    });
  });

  describe('update', () => {
    it('should update teacher fields', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });

      const updated = await service.update(mockTeacher.id, {
        name: 'Nguyễn Văn Đã Đổi Tên',
        role: TeacherRole.ADMIN,
      });

      expect(updated.name).toBe('Nguyễn Văn Đã Đổi Tên');
      expect(updated.role).toBe(TeacherRole.ADMIN);
      expect(mockTeacherRepo.save).toHaveBeenCalled();
    });

    it('should throw ConflictException if updating to existing employeeCode', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });

      const qb = {
        where: vi.fn().mockReturnThis(),
        andWhere: vi.fn().mockReturnThis(),
        getOne: vi.fn().mockResolvedValue({ id: 'other-id', name: 'Other Teacher' }),
      };
      mockTeacherRepo.createQueryBuilder.mockReturnValue(qb);

      await expect(
        service.update(mockTeacher.id, {
          employeeCode: 'EXISTING_CODE',
        }),
      ).rejects.toThrow(ConflictException);
    });
  });

  describe('setStatus and updateEmbeddingPath', () => {
    it('should update status', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });
      const result = await service.setStatus(mockTeacher.id, TeacherStatus.INACTIVE);
      expect(result.status).toBe(TeacherStatus.INACTIVE);
    });

    it('should update embedding path', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });
      const result = await service.updateEmbeddingPath(mockTeacher.id, '/data/teachers/GV999.npy');
      expect(result.embeddingPath).toBe('/data/teachers/GV999.npy');
    });
  });

  describe('remove', () => {
    it('should delete teacher and cascade transactions if any', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });
      mockTxRepo.count.mockResolvedValue(0);
      mockTxRepo.find = vi.fn().mockResolvedValue([{ id: 'tx-1' }]);
      mockTxRepo.remove = vi.fn().mockResolvedValue([{ id: 'tx-1' }]);

      const result = await service.remove(mockTeacher.id);
      expect(result.success).toBe(true);
      expect(result.action).toBe('deleted');
      expect(mockTxRepo.remove).toHaveBeenCalled();
      expect(mockTeacherRepo.remove).toHaveBeenCalled();
    });

    it('should delete teacher when 0 transactions exist', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });
      mockTxRepo.count.mockResolvedValue(0);
      mockTxRepo.find = vi.fn().mockResolvedValue([]);

      const result = await service.remove(mockTeacher.id);
      expect(result.success).toBe(true);
      expect(result.action).toBe('deleted');
      expect(mockTeacherRepo.remove).toHaveBeenCalled();
    });

    it('should throw BadRequestException when teacher has active transactions', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });
      mockTxRepo.count.mockResolvedValue(1);
      mockTxRepo.find = vi.fn();

      await expect(service.remove(mockTeacher.id)).rejects.toThrow(BadRequestException);
      expect(mockTxRepo.find).not.toHaveBeenCalled();
      expect(mockTeacherRepo.remove).not.toHaveBeenCalled();
    });
  });

  describe('getTeacherStats', () => {
    it('should return teacher statistics', async () => {
      mockTeacherRepo.findOneBy.mockResolvedValue({ ...mockTeacher });
      mockTxRepo.count
        .mockResolvedValueOnce(10) // total
        .mockResolvedValueOnce(2); // active

      const stats = await service.getTeacherStats(mockTeacher.id);
      expect(stats.totalTransactions).toBe(10);
      expect(stats.activeTransactions).toBe(2);
      expect(stats.teacher.id).toBe(mockTeacher.id);
    });
  });
});
