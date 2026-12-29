import { Injectable, NotFoundException, ConflictException, BadRequestException, Optional } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { DataSource, Repository } from 'typeorm';
import * as fs from 'fs';
import * as path from 'path';
import { execFile } from 'child_process';
import { promisify } from 'util';
import { Equipment, EquipmentStatus } from './equipment.entity.js';
import { EquipmentIncident, IncidentStatus, IncidentType } from './equipment-incident.entity.js';
import { LectureHall } from '../lecture-halls/lecture-hall.entity.js';
import { TransactionItem } from '../transactions/transaction-item.entity.js';
import { CreateEquipmentDto } from './dto/create-equipment.dto.js';
import { UpdateEquipmentDto } from './dto/update-equipment.dto.js';
import { QueryEquipmentDto } from './dto/query-equipment.dto.js';

const execFileAsync = promisify(execFile);

@Injectable()
export class EquipmentsService {
  constructor(
    @InjectRepository(Equipment)
    private readonly equipmentRepo: Repository<Equipment>,
    private readonly dataSource: DataSource,
    @Optional()
    @InjectRepository(EquipmentIncident)
    private readonly incidentRepo?: Repository<EquipmentIncident>,
  ) {}

  async findAll(query?: QueryEquipmentDto): Promise<Equipment[]> {
    const qb = this.equipmentRepo
      .createQueryBuilder('e')
      .leftJoinAndSelect('e.lectureHall', 'lectureHall')
      .leftJoinAndSelect('e.createdByManager', 'createdByManager');

    if (query?.search?.trim()) {
      const s = `%${query.search.trim()}%`;
      qb.andWhere('(e.name ILIKE :s OR e.epc ILIKE :s OR e.type ILIKE :s OR e.room ILIKE :s OR lectureHall.name ILIKE :s OR lectureHall.code ILIKE :s)', { s });
    }

    if (query?.type?.trim()) {
      qb.andWhere('e.type = :type', { type: query.type.trim() });
    }

    if (query?.status) {
      qb.andWhere('e.status = :status', { status: query.status });
    }

    qb.orderBy('e.createdAt', 'DESC');
    return qb.getMany();
  }

  async findById(id: string): Promise<Equipment> {
    const equipment = await this.equipmentRepo.findOne({
      where: { id },
      relations: { lectureHall: true, createdByManager: true },
    });
    if (!equipment) throw new NotFoundException(`Equipment ${id} not found`);
    return equipment;
  }

  /** Hot path: gọi sau mỗi lần RFID Single Scan */
  async findByEpc(epc: string): Promise<Equipment> {
    const equipment = await this.equipmentRepo.findOne({
      where: { epc: epc.trim().toUpperCase() },
      relations: { lectureHall: true, createdByManager: true },
    });
    if (!equipment) throw new NotFoundException(`No equipment registered for EPC: ${epc}`);
    return equipment;
  }

  async create(dto: CreateEquipmentDto): Promise<Equipment> {
    if (dto.id) {
      const existingById = await this.equipmentRepo.findOneBy({ id: dto.id });
      if (existingById) {
        return existingById;
      }
    }

    const epc = dto.epc.trim().toUpperCase();
    if (!epc) throw new BadRequestException('Mã thẻ RFID trống.');
    const exists = await this.equipmentRepo.findOneBy({ epc });
    if (exists) throw new ConflictException(`EPC ${dto.epc} is already registered`);

    let lectureHallId = dto.lectureHallId;
    if (!lectureHallId) {
      const defaultHall = await this.dataSource.getRepository(LectureHall).findOne({ where: {}, order: { code: 'ASC' } });
      if (defaultHall) {
        lectureHallId = defaultHall.id;
      }
    }

    if (!lectureHallId) throw new BadRequestException('Cần tạo giảng đường trước khi thêm thiết bị.');
    const equipment = this.equipmentRepo.create({
      ...dto,
      epc,
      lectureHallId,
    });
    return this.equipmentRepo.save(equipment);
  }

  async findAllIncidents(status?: IncidentStatus): Promise<EquipmentIncident[]> {
    if (!this.incidentRepo) return [];
    return this.incidentRepo.find({
      where: status ? { status } : {},
      relations: { equipment: { lectureHall: true } },
      order: { reportedAt: 'DESC', createdAt: 'DESC' },
    });
  }

  async findIncidentsByEquipment(equipmentId: string): Promise<EquipmentIncident[]> {
    await this.findById(equipmentId);
    if (!this.incidentRepo) return [];
    return this.incidentRepo.find({
      where: { equipmentId },
      relations: { equipment: { lectureHall: true } },
      order: { reportedAt: 'DESC', createdAt: 'DESC' },
    });
  }

  async update(id: string, dto: UpdateEquipmentDto): Promise<Equipment> {
    if (dto.epc !== undefined) {
      dto.epc = dto.epc.trim().toUpperCase();
      if (!dto.epc) throw new BadRequestException('Mã thẻ RFID trống.');
    }
    return this.dataSource.transaction(async manager => {
      const repo = manager.getRepository(Equipment);
      const incidentRepo = manager.getRepository(EquipmentIncident);
      const equipment = await repo.findOne({ where: { id }, lock: { mode: 'pessimistic_write' } });
      if (!equipment) throw new NotFoundException(`Equipment ${id} not found`);
      if (dto.status === EquipmentStatus.BORROWED ||
          (equipment.status === EquipmentStatus.BORROWED &&
           (dto.status !== undefined || (dto.epc && dto.epc !== equipment.epc) ||
            (dto.lectureHallId && dto.lectureHallId !== equipment.lectureHallId)))) {
        throw new BadRequestException('Trạng thái mượn, mã thẻ và giảng đường phải khớp với phiếu mượn.');
      }
    const prevStatus = equipment.status;
    const prevReportedAtMs = equipment.reportedAt ? new Date(equipment.reportedAt).getTime() : null;

    if (dto.epc && dto.epc !== equipment.epc) {
      const exists = await repo.findOneBy({ epc: dto.epc });
      if (exists) {
        throw new ConflictException(`EPC ${dto.epc} is already registered`);
      }
      equipment.epc = dto.epc;
    }

    if (dto.name !== undefined) equipment.name = dto.name;
    if (dto.type !== undefined) equipment.type = dto.type;
    if (dto.room !== undefined) equipment.room = dto.room;
    if (dto.notes !== undefined) equipment.notes = dto.notes;
    if (dto.status !== undefined) equipment.status = dto.status;
    if (dto.lectureHallId !== undefined) equipment.lectureHallId = dto.lectureHallId;
    if (dto.createdByManagerId !== undefined) equipment.createdByManagerId = dto.createdByManagerId;

    if (dto.reportedBy !== undefined) {
      equipment.reportedBy = dto.reportedBy;
    } else if (dto.status === EquipmentStatus.AVAILABLE) {
      equipment.reportedBy = null;
    }

    if (dto.reportedAt !== undefined) {
      equipment.reportedAt = dto.reportedAt ? new Date(dto.reportedAt) : null;
    } else if (dto.status === EquipmentStatus.AVAILABLE) {
      equipment.reportedAt = null;
    }

    if (dto.reportReason !== undefined) {
      equipment.reportReason = dto.reportReason;
    } else if (dto.status === EquipmentStatus.AVAILABLE) {
      equipment.reportReason = null;
    }

    const saved = await repo.save(equipment);

      if (saved.status === EquipmentStatus.AVAILABLE && prevStatus !== EquipmentStatus.AVAILABLE) {
        await incidentRepo.update(
          { equipmentId: saved.id, status: IncidentStatus.OPEN },
          {
            status: IncidentStatus.RESOLVED,
            resolvedAt: new Date(),
            resolvedNote: 'Đã khắc phục / chuyển về Sẵn sàng',
          },
        );
      } else if (
        (saved.status === EquipmentStatus.DAMAGED || saved.status === EquipmentStatus.LOST) &&
        (prevStatus !== saved.status ||
          (saved.reportedAt ? new Date(saved.reportedAt).getTime() : null) !== prevReportedAtMs)
      ) {
        const inc = incidentRepo.create({
          equipmentId: saved.id,
          transactionId: null,
          incidentType:
            saved.status === EquipmentStatus.LOST ? IncidentType.LOST : IncidentType.DAMAGED,
          status: IncidentStatus.OPEN,
          reportedBy: saved.reportedBy || 'Quản lý',
          reportedAt: saved.reportedAt ? new Date(saved.reportedAt) : new Date(),
          reason:
            saved.reportReason ||
            (saved.status === EquipmentStatus.LOST ? 'Báo mất thiết bị' : 'Báo hỏng thiết bị'),
        });
        await incidentRepo.save(inc);
      }
      return saved;
    });
  }

  async remove(id: string): Promise<void> {
    const equipment = await this.findById(id);
    if (equipment.status === EquipmentStatus.BORROWED) {
      throw new BadRequestException(
        `Không thể xóa thiết bị "${equipment.name}" vì đang được mượn. Hãy hoàn trả hoặc hủy phiếu mượn trước.`,
      );
    }

    await this.dataSource.transaction(async (manager) => {
      const lockedEq = await manager
        .getRepository(Equipment)
        .createQueryBuilder('e')
        .setLock('pessimistic_write')
        .where('e.id = :id', { id })
        .getOne();

      if (!lockedEq) {
        throw new NotFoundException(`Equipment ${id} not found`);
      }
      if (lockedEq.status === EquipmentStatus.BORROWED) {
        throw new BadRequestException(
          `Không thể xóa thiết bị "${lockedEq.name}" vì đang được mượn. Hãy hoàn trả hoặc hủy phiếu mượn trước.`,
        );
      }

      if (await manager.getRepository(TransactionItem).countBy({ equipmentId: id }) ||
          await manager.getRepository(EquipmentIncident).countBy({ equipmentId: id })) {
        throw new BadRequestException('Thiết bị đã có lịch sử. Hãy chuyển sang Bảo trì để giữ lại dữ liệu.');
      }
      await manager.getRepository(Equipment).delete(id);
    });
  }

  /**
   * Chuyển trạng thái thiết bị — dùng SELECT FOR UPDATE để chống race condition.
   * Phải được gọi bên trong một DB transaction.
   */
  async changeStatus(
    id: string,
    newStatus: EquipmentStatus,
    allowedFrom: EquipmentStatus[],
  ): Promise<Equipment> {
    return this.dataSource.transaction(async (manager) => {
      const equipment = await manager
        .getRepository(Equipment)
        .createQueryBuilder('e')
        .setLock('pessimistic_write')
        .where('e.id = :id', { id })
        .getOne();

      if (!equipment) throw new NotFoundException(`Equipment ${id} not found`);

      if (!allowedFrom.includes(equipment.status)) {
        throw new BadRequestException(
          `Cannot change status from ${equipment.status} to ${newStatus}`,
        );
      }

      equipment.status = newStatus;
      return manager.save(equipment);
    });
  }

  async scanRfidHardware(): Promise<{ success: boolean; epc?: string; message: string }> {
    const cBinCandidates = [
      path.resolve(process.cwd(), '../kiosk/iot/bin/rfid_reader_c'),
      path.resolve(process.cwd(), 'kiosk/iot/bin/rfid_reader_c'),
    ];
    const cBinPath = cBinCandidates.find((p) => fs.existsSync(p)) ?? cBinCandidates[0];
    if (fs.existsSync('/dev/i2c-1') && fs.existsSync(cBinPath)) {
      try {
        const { stdout } = await execFileAsync(cBinPath, ['--once'], { timeout: 15000 });
        const match = stdout.match(/UID:\s*\[(.*?)\]/);
        if (match && match[1]) {
          const epc = match[1].trim().toUpperCase();
          return { success: true, epc, message: `Quét thành công thẻ UID: ${epc}` };
        }
      } catch {
        return { success: false, message: 'Hết thời gian chờ quẹt thẻ (15s) hoặc đầu đọc không phản hồi' };
      }
    }
    return { success: false, message: 'Không phát hiện cổng I2C (/dev/i2c-1). Hãy dùng đầu đọc USB hoặc quét thẻ mẫu.' };
  }
}
