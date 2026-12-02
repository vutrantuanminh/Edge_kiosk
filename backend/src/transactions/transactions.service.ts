import { Injectable, NotFoundException, BadRequestException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { DataSource, Repository } from 'typeorm';
import { Transaction, TransactionStatus, TransactionType } from './transaction.entity.js';
import { TransactionItem, ItemStatus } from './transaction-item.entity.js';
import { Equipment, EquipmentStatus } from '../equipments/equipment.entity.js';
import { Teacher, TeacherStatus } from '../teachers/teacher.entity.js';

@Injectable()
export class TransactionsService {
  constructor(
    @InjectRepository(Transaction)
    private readonly txRepo: Repository<Transaction>,
    @InjectRepository(TransactionItem)
    private readonly itemRepo: Repository<TransactionItem>,
    private readonly dataSource: DataSource,
  ) {}

  findAll(): Promise<Transaction[]> {
    return this.txRepo.find({
      relations: { teacher: true, lectureHall: true, items: { equipment: true } },
      order: { createdAt: 'DESC' },
    });
  }

  /** Lấy tất cả lượt mượn đang ACTIVE để Kiosk đồng bộ cache offline */
  findAllActive(): Promise<Transaction[]> {
    return this.txRepo.find({
      where: { status: TransactionStatus.ACTIVE },
      relations: { teacher: true, lectureHall: true, items: { equipment: true } },
      order: { createdAt: 'DESC' },
    });
  }

  private parseOccurredAt(occurredAt?: string): Date | null {
    if (!occurredAt) return null;
    const parsed = new Date(occurredAt);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }

  async findById(id: string): Promise<Transaction> {
    const tx = await this.txRepo.findOne({
      where: { id },
      relations: { teacher: true, lectureHall: true, items: { equipment: true } },
    });
    if (!tx) throw new NotFoundException(`Transaction ${id} not found`);
    return tx;
  }

  /** Lấy transaction ACTIVE của giáo viên (dùng index teacher_id + status) */
  async findActiveByTeacher(teacherId: string): Promise<Transaction | null> {
    const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
    if (!uuidRegex.test(teacherId)) return null;
    return this.txRepo.findOne({
      where: { teacherId, status: TransactionStatus.ACTIVE },
      relations: { lectureHall: true, items: { equipment: true } },
    });
  }

  /**
   * Tạo borrow transaction.
   * Trong cùng 1 DB transaction:
   *   1. Lock từng equipment → kiểm tra AVAILABLE
   *   2. Đổi status → BORROWED
   *   3. Xác định giảng đường (lectureHallId) của thiết bị
   *   4. Tạo Transaction + TransactionItems
   */
  async createBorrow(
    teacherId: string,
    equipmentIds: string[],
    lectureHallId?: string,
    clientTxId?: string,
    occurredAt?: string,
  ): Promise<Transaction> {
    const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
    if (!uuidRegex.test(teacherId)) {
      throw new BadRequestException(`Mã định danh giáo viên không hợp lệ (${teacherId}). Vui lòng đồng bộ lại.`);
    }
    if (equipmentIds.length === 0) throw new BadRequestException('Equipment list cannot be empty');

    const normalizedClientTxId = clientTxId?.trim() || null;
    if (normalizedClientTxId) {
      const existingByClientTx = await this.txRepo.findOne({
        where: { clientTxId: normalizedClientTxId },
        relations: { items: { equipment: true }, lectureHall: true },
      });
      if (existingByClientTx) {
        return existingByClientTx;
      }
    }

    const eventDate = this.parseOccurredAt(occurredAt);

    try {
      return await this.dataSource.transaction(async (manager) => {
        // 0. Xác thực giáo viên tồn tại và đang hoạt động
        const teacher = await manager.getRepository(Teacher).findOne({
          where: { id: teacherId, status: TeacherStatus.ACTIVE },
        });
        if (!teacher) {
          throw new BadRequestException('Giáo viên không tồn tại trong hệ thống hoặc tài khoản đã bị khóa/xóa.');
        }

        // Kiểm tra không có active transaction đang tồn tại
        const existing = await manager.getRepository(Transaction).findOne({
          where: { teacherId, status: TransactionStatus.ACTIVE },
        });
        if (existing) throw new BadRequestException(`Giáo viên "${teacher.name}" đang có lượt mượn chưa hoàn trả.`);

        // Lock và validate từng thiết bị
        const equipments: Equipment[] = [];
        for (const eqId of equipmentIds) {
          const equipment = await manager
            .getRepository(Equipment)
            .createQueryBuilder('e')
            .setLock('pessimistic_write')
            .where('e.id = :id', { id: eqId })
            .getOne();

          if (!equipment) throw new NotFoundException(`Equipment ${eqId} not found`);
          if (equipment.status !== EquipmentStatus.AVAILABLE) {
            throw new BadRequestException(`Equipment "${equipment.name}" is not available (status: ${equipment.status})`);
          }

          equipment.status = EquipmentStatus.BORROWED;
          await manager.save(equipment);
          equipments.push(equipment);
        }

        // Xác định lectureHallId của lượt mượn:
        // Ưu tiên lectureHallId do Kiosk gửi lên, hoặc lấy lectureHallId từ thiết bị
        const targetHallId = lectureHallId || equipments[0].lectureHallId;

        // Kiểm tra bắt buộc: lectureHallId phải tồn tại (NOT NULL trong DB)
        if (!targetHallId) {
          throw new BadRequestException(
            'Không xác định được giảng đường (lectureHallId). ' +
            'Kiosk cần kết nối mạng để lấy Hall ID, hoặc thiết bị cần được gán giảng đường trước.'
          );
        }

        // Kiểm tra thiết bị có cùng giảng đường không
        for (const eq of equipments) {
          if (eq.lectureHallId && targetHallId && eq.lectureHallId !== targetHallId) {
            throw new BadRequestException(`Thiết bị "${eq.name}" (${eq.epc}) không thuộc giảng đường của giao dịch này.`);
          }
        }

        // Tạo transaction (giữ nguyên thời điểm thực tế ở Kiosk nếu có offline occurredAt)
        const tx = manager.getRepository(Transaction).create({
          teacherId,
          lectureHallId: targetHallId,
          type: TransactionType.BORROW,
          status: TransactionStatus.ACTIVE,
          clientTxId: normalizedClientTxId,
          ...(eventDate ? { createdAt: eventDate } : {}),
        });
        const savedTx = await manager.save(tx);

        // Tạo các items
        const items = equipments.map((eq) =>
          manager.getRepository(TransactionItem).create({
            transactionId: savedTx.id,
            equipmentId: eq.id,
            itemStatus: ItemStatus.BORROWED,
            ...(eventDate ? { scannedAt: eventDate } : {}),
          }),
        );
        await manager.save(items);

        return manager.getRepository(Transaction).findOne({
          where: { id: savedTx.id },
          relations: { items: { equipment: true }, lectureHall: true },
        }) as Promise<Transaction>;
      });
    } catch (err: any) {
      if (normalizedClientTxId && err?.code === '23505') {
        const existingByClientTx = await this.txRepo.findOne({
          where: { clientTxId: normalizedClientTxId },
          relations: { items: { equipment: true }, lectureHall: true },
        });
        if (existingByClientTx) return existingByClientTx;
      }
      throw err;
    }
  }

  /**
   * Xử lý trả thiết bị.
   * scannedEpcList: danh sách EPC giáo viên đã quét khi trả.
   * So sánh với danh sách borrowed items → xác định returned / missing / wrong.
   */
  async processReturn(
    teacherId: string,
    scannedEpcList: string[],
    clientTxId?: string,
    occurredAt?: string,
  ): Promise<Transaction> {
    const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
    if (!uuidRegex.test(teacherId)) {
      throw new BadRequestException(`Mã định danh giáo viên không hợp lệ (${teacherId}).`);
    }

    const normalizedClientTxId = clientTxId?.trim() || null;
    if (normalizedClientTxId) {
      const existingByReturnClientTx = await this.txRepo.findOne({
        where: { returnClientTxId: normalizedClientTxId },
        relations: { items: { equipment: true }, lectureHall: true },
      });
      if (existingByReturnClientTx) {
        return existingByReturnClientTx;
      }
    }

    const eventDate = this.parseOccurredAt(occurredAt);

    return this.dataSource.transaction(async (manager) => {
      const tx = await manager.getRepository(Transaction).findOne({
        where: { teacherId, status: TransactionStatus.ACTIVE },
        relations: { items: { equipment: true }, lectureHall: true },
      });
      if (!tx) throw new NotFoundException('No active borrow transaction found for this teacher');

      // Tập EPC đang mượn
      const borrowedEpcMap = new Map(
        tx.items.map((item) => [item.equipment.epc, item]),
      );

      const scannedSet = new Set(scannedEpcList);

      // Cập nhật từng item
      for (const item of tx.items) {
        const epc = item.equipment.epc;
        if (scannedSet.has(epc)) {
          // Trả đúng
          item.itemStatus = ItemStatus.RETURNED;
          if (eventDate) {
            item.scannedAt = eventDate;
          }
          const equipment = await manager.getRepository(Equipment).findOneBy({ id: item.equipmentId });
          if (equipment) {
            equipment.status = EquipmentStatus.AVAILABLE;
            await manager.save(equipment);
          }
        } else {
          // Thiếu
          item.itemStatus = ItemStatus.MISSING;
        }
        await manager.save(item);
      }

      // Ghi nhận thiết bị quét nhầm (không thuộc transaction này)
      for (const epc of scannedEpcList) {
        if (!borrowedEpcMap.has(epc)) {
          const wrongEquipment = await manager.getRepository(Equipment).findOneBy({ epc });
          if (wrongEquipment) {
            const wrongItem = manager.getRepository(TransactionItem).create({
              transactionId: tx.id,
              equipmentId: wrongEquipment.id,
              itemStatus: ItemStatus.WRONG,
              ...(eventDate ? { scannedAt: eventDate } : {}),
            });
            await manager.save(wrongItem);
          }
        }
      }

      // Đóng transaction
      tx.status = TransactionStatus.COMPLETED;
      tx.returnClientTxId = normalizedClientTxId;
      tx.completedAt = eventDate ?? new Date();
      await manager.save(tx);

      return manager.getRepository(Transaction).findOne({
        where: { id: tx.id },
        relations: { items: { equipment: true }, lectureHall: true },
      }) as Promise<Transaction>;
    });
  }

  async cancel(id: string): Promise<Transaction> {
    return this.dataSource.transaction(async (manager) => {
      const tx = await manager.getRepository(Transaction).findOne({
        where: { id },
        relations: { items: { equipment: true }, lectureHall: true },
      });
      if (!tx) throw new NotFoundException(`Transaction ${id} not found`);
      if (tx.status !== TransactionStatus.ACTIVE) {
        throw new BadRequestException('Only active transactions can be cancelled');
      }

      // Hoàn trạng thái thiết bị về AVAILABLE
      for (const item of tx.items) {
        if (item.itemStatus === ItemStatus.BORROWED) {
          const equipment = await manager.getRepository(Equipment).findOneBy({ id: item.equipmentId });
          if (equipment) {
            equipment.status = EquipmentStatus.AVAILABLE;
            await manager.save(equipment);
          }
        }
      }

      tx.status = TransactionStatus.CANCELLED;
      tx.completedAt = new Date();
      return manager.save(tx);
    });
  }
}
