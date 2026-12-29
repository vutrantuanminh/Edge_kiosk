import { isUUID } from 'class-validator';
import { Injectable, NotFoundException, BadRequestException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { DataSource, Repository } from 'typeorm';
import { Transaction, TransactionStatus, TransactionType } from './transaction.entity.js';
import { TransactionItem, ItemStatus } from './transaction-item.entity.js';
import { Equipment, EquipmentStatus } from '../equipments/equipment.entity.js';
import {
  EquipmentIncident,
  IncidentStatus,
  IncidentType,
} from '../equipments/equipment-incident.entity.js';
import { Teacher, TeacherStatus } from '../teachers/teacher.entity.js';
import type { ReturnIncidentDto } from './dto/return.dto.js';

@Injectable()
export class TransactionsService {
  constructor(
    @InjectRepository(Transaction)
    private readonly txRepo: Repository<Transaction>,
    private readonly dataSource: DataSource,
  ) {}

  findAll(limit?: number): Promise<Transaction[]> {
    return this.txRepo.find({
      relations: { teacher: true, lectureHall: true, items: { equipment: true } },
      take: limit,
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
    if (!isUUID(teacherId)) return null;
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
    if (!isUUID(teacherId)) {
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
        if (existingByClientTx.teacherId !== teacherId) throw new BadRequestException('Mã giao dịch đã được sử dụng.');
        return existingByClientTx;
      }
    }

    const eventDate = this.parseOccurredAt(occurredAt);

    try {
      return await this.dataSource.transaction(async (manager) => {
        // 0. Xác thực giáo viên tồn tại và đang hoạt động
        const teacher = await manager.getRepository(Teacher).findOne({
          where: { id: teacherId, status: TeacherStatus.ACTIVE },
          lock: { mode: 'pessimistic_write' },
        });
        if (!teacher) {
          throw new BadRequestException('Giáo viên không tồn tại trong hệ thống hoặc tài khoản đã bị khóa/xóa.');
        }

        // Kiểm tra lại sau khi chờ khóa giáo viên để xử lý yêu cầu gửi lại đồng thời.
        if (normalizedClientTxId) {
          const replay = await manager.getRepository(Transaction).findOne({
            where: { clientTxId: normalizedClientTxId, teacherId },
            relations: { items: { equipment: true }, lectureHall: true },
          });
          if (replay) return replay;
        }

        // Kiểm tra không có active transaction đang tồn tại
        const existing = await manager.getRepository(Transaction).findOne({
          where: { teacherId, status: TransactionStatus.ACTIVE },
        });
        if (existing) throw new BadRequestException(`Giáo viên "${teacher.name}" đang có lượt mượn chưa hoàn trả.`);

        // Lock và validate từng thiết bị
        const equipments: Equipment[] = [];
        for (const eqId of [...equipmentIds].sort()) {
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
          if (eq.lectureHallId !== targetHallId) {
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
        if (existingByClientTx?.teacherId === teacherId) return existingByClientTx;
      }
      throw err;
    }
  }

  /**
   * Xử lý trả thiết bị.
   * scannedEpcList: danh sách EPC giáo viên đã quét / tích chọn khi trả.
   * incidents: danh sách thiết bị báo hỏng / báo mất ngay trong cùng DB transaction.
   * So sánh với danh sách borrowed items → xác định returned / damaged / lost / missing / wrong.
   */
  async processReturn(
    teacherId: string,
    scannedEpcList: string[],
    clientTxId?: string,
    occurredAt?: string,
    incidents?: ReturnIncidentDto[],
    lectureHallId?: string,
    borrowRef?: string,
  ): Promise<Transaction> {
    if (!isUUID(teacherId)) {
      throw new BadRequestException(`Mã định danh giáo viên không hợp lệ (${teacherId}).`);
    }

    const normalizedClientTxId = clientTxId?.trim() || null;
    if (normalizedClientTxId) {
      const existingByReturnClientTx = await this.txRepo.findOne({
        where: { returnClientTxId: normalizedClientTxId },
        relations: { items: { equipment: true }, lectureHall: true },
      });
      if (existingByReturnClientTx) {
        if (existingByReturnClientTx.teacherId !== teacherId) throw new BadRequestException('Mã giao dịch đã được sử dụng.');
        return existingByReturnClientTx;
      }
    }

    const eventDate = this.parseOccurredAt(occurredAt);
    const eventTime = eventDate ?? new Date();

    const scannedSet = new Set(scannedEpcList
      .map((epc) => epc.trim().toUpperCase())
      .filter(Boolean));

    const incidentMap = new Map<string, ReturnIncidentDto>();
    for (const inc of incidents || []) {
      const normEpc = inc?.epc?.trim().toUpperCase();
      if (!normEpc || scannedSet.has(normEpc) || incidentMap.has(normEpc)) {
        throw new BadRequestException('Mỗi thiết bị chỉ được chọn một trạng thái khi trả.');
      }
      incidentMap.set(normEpc, inc);
    }

    return this.dataSource.transaction(async (manager) => {
      const repo = manager.getRepository(Transaction);
      const active = await repo.findOne({
        where: { teacherId, status: TransactionStatus.ACTIVE },
        lock: { mode: 'pessimistic_write' },
      });
      if (normalizedClientTxId) {
        const replay = await repo.findOne({
          where: { returnClientTxId: normalizedClientTxId, teacherId },
          relations: { items: { equipment: true }, lectureHall: true },
        });
        if (replay) return replay;
      }
      if (!active) throw new NotFoundException('No active borrow transaction found for this teacher');
      if (borrowRef && borrowRef !== active.id && borrowRef !== active.clientTxId) {
        throw new BadRequestException('Phiếu mượn đã thay đổi. Vui lòng kiểm tra lại trước khi trả.');
      }
      const tx = await repo.findOne({
        where: { id: active.id },
        relations: { teacher: true, items: { equipment: true }, lectureHall: true },
      });
      if (!tx) throw new NotFoundException('No active borrow transaction found for this teacher');

      // Bắt buộc trả tại đúng tòa nhà đã mượn
      if (lectureHallId && tx.lectureHallId && tx.lectureHallId !== lectureHallId) {
        const hallLabel = tx.lectureHall
          ? `${tx.lectureHall.name} (${tx.lectureHall.code})`
          : 'giảng đường đã mượn';
        throw new BadRequestException(
          `Phiếu mượn này thuộc ${hallLabel}, bắt buộc phải hoàn trả tại đúng tòa nhà đó.`,
        );
      }

      const defaultReporter = tx.teacher
        ? tx.teacher.employeeCode
          ? `${tx.teacher.name} (${tx.teacher.employeeCode})`
          : tx.teacher.name
        : 'Giảng viên';

      const incidentRepo = manager.getRepository(EquipmentIncident);

      // Tập EPC đang mượn (chuẩn hóa viết hoa)
      const borrowedEpcMap = new Map(
        tx.items.map((item) => [(item.equipment.epc || '').trim().toUpperCase(), item]),
      );

      for (const epc of incidentMap.keys()) {
        if (!borrowedEpcMap.has(epc)) {
          throw new BadRequestException('Thiết bị báo sự cố không thuộc phiếu mượn.');
        }
      }
      if (!incidentMap.size && ![...scannedSet].some(epc => borrowedEpcMap.has(epc))) {
        throw new BadRequestException('Cần trả hoặc báo sự cố ít nhất một thiết bị thuộc phiếu mượn.');
      }

      // Cập nhật từng item và thiết bị tương ứng nguyên tử trong cùng transaction
      for (const item of tx.items) {
        const epc = (item.equipment.epc || '').trim().toUpperCase();
        const equipment = item.equipment;

        if (scannedSet.has(epc)) {
          // Trả đúng
          item.itemStatus = ItemStatus.RETURNED;
          if (eventDate) {
            item.scannedAt = eventDate;
          }
          if (equipment) {
            equipment.status = EquipmentStatus.AVAILABLE;
            equipment.reportedBy = null;
            equipment.reportedAt = null;
            equipment.reportReason = null;
            await manager.save(equipment);
          }
        } else if (incidentMap.has(epc)) {
          // Báo hỏng / báo mất nguyên tử
          const inc = incidentMap.get(epc)!;
          item.itemStatus =
            inc.status === EquipmentStatus.LOST ? ItemStatus.LOST : ItemStatus.DAMAGED;
          if (eventDate) {
            item.scannedAt = eventDate;
          }
          if (equipment) {
            equipment.status = inc.status;
            equipment.reportedBy = inc.reportedBy?.trim() || defaultReporter;
            equipment.reportedAt = eventTime;
            equipment.reportReason =
              inc.reason?.trim() ||
              (inc.status === EquipmentStatus.LOST ? 'Báo mất khi trả' : 'Báo hỏng khi trả');
            await manager.save(equipment);
          }
          if (incidentRepo?.create) {
            const incEntity = incidentRepo.create({
              equipmentId: item.equipmentId,
              transactionId: tx.id,
              incidentType:
                inc.status === EquipmentStatus.LOST ? IncidentType.LOST : IncidentType.DAMAGED,
              status: IncidentStatus.OPEN,
              reportedBy: inc.reportedBy?.trim() || defaultReporter,
              reportedAt: eventTime,
              reason:
                inc.reason?.trim() ||
                (inc.status === EquipmentStatus.LOST ? 'Báo mất khi trả' : 'Báo hỏng khi trả'),
            });
            await manager.save(incEntity);
          }
        } else {
          // Trả thiếu -> ghi nhận MISSING trên item và chuyển thiết bị sang LOST để hiện trong tab Sự cố
          item.itemStatus = ItemStatus.MISSING;
          if (equipment) {
            equipment.status = EquipmentStatus.LOST;
            equipment.reportedBy = defaultReporter;
            equipment.reportedAt = eventTime;
            equipment.reportReason = 'Trả thiếu thiết bị khi hoàn trả';
            await manager.save(equipment);
          }
          if (incidentRepo?.create) {
            const missingEntity = incidentRepo.create({
              equipmentId: item.equipmentId,
              transactionId: tx.id,
              incidentType: IncidentType.MISSING,
              status: IncidentStatus.OPEN,
              reportedBy: defaultReporter,
              reportedAt: eventTime,
              reason: 'Trả thiếu thiết bị khi hoàn trả',
            });
            await manager.save(missingEntity);
          }
        }
        await manager.save(item);
      }

      // Ghi nhận thiết bị quét nhầm (không thuộc transaction này)
      for (const epc of scannedSet) {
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
      tx.completedAt = eventTime;
      await manager.save(tx);

      return manager.getRepository(Transaction).findOne({
        where: { id: tx.id },
        relations: { items: { equipment: true }, lectureHall: true },
      }) as Promise<Transaction>;
    });
  }

  async cancel(id: string): Promise<Transaction> {
    return this.dataSource.transaction(async (manager) => {
      const repo = manager.getRepository(Transaction);
      const locked = await repo.findOne({ where: { id }, lock: { mode: 'pessimistic_write' } });
      if (!locked) throw new NotFoundException(`Transaction ${id} not found`);
      const tx = await repo.findOne({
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
          const equipment = item.equipment;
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
