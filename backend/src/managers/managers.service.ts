import { Injectable, NotFoundException, ConflictException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Manager } from './manager.entity.js';
import { LectureHall } from '../lecture-halls/lecture-hall.entity.js';
import { CreateManagerDto } from './dto/create-manager.dto.js';
import { UpdateManagerDto } from './dto/update-manager.dto.js';

@Injectable()
export class ManagersService {
  constructor(
    @InjectRepository(Manager)
    private readonly managerRepo: Repository<Manager>,
    @InjectRepository(LectureHall)
    private readonly hallRepo: Repository<LectureHall>,
  ) {}

  async findAll(): Promise<Manager[]> {
    return this.managerRepo.find({
      relations: { lectureHall: true },
      order: { managerCode: 'ASC' },
    });
  }

  async findById(id: string): Promise<Manager> {
    const manager = await this.managerRepo.findOne({
      where: { id },
      relations: { lectureHall: true, createdTeachers: true, createdEquipments: true },
    });
    if (!manager) throw new NotFoundException(`Cán bộ quản lý ${id} không tồn tại`);
    return manager;
  }

  async findByCode(managerCode: string): Promise<Manager> {
    const code = managerCode.toUpperCase().trim();
    const manager = await this.managerRepo.findOne({
      where: { managerCode: code },
      relations: { lectureHall: true, createdTeachers: true, createdEquipments: true },
    });
    if (!manager) throw new NotFoundException(`Cán bộ quản lý "${managerCode}" không tồn tại`);
    return manager;
  }

  async findByRfid(rfidCardEpc: string): Promise<Manager> {
    const epc = rfidCardEpc.trim().toUpperCase();
    const manager = await this.managerRepo.findOne({
      where: { rfidCardEpc: epc },
      relations: { lectureHall: true, createdTeachers: true, createdEquipments: true },
    });
    if (!manager) {
      throw new NotFoundException(`Không tìm thấy cán bộ quản lý với thẻ RFID "${rfidCardEpc}"`);
    }
    return manager;
  }

  async create(dto: CreateManagerDto): Promise<Manager> {
    const code = dto.managerCode.toUpperCase().trim();
    const exists = await this.managerRepo.findOneBy({ managerCode: code });
    if (exists) throw new ConflictException(`Mã cán bộ "${code}" đã tồn tại`);

    let rfidEpc: string | null = null;
    if (dto.rfidCardEpc && dto.rfidCardEpc.trim()) {
      rfidEpc = dto.rfidCardEpc.trim().toUpperCase();
      const duplicateRfid = await this.managerRepo.findOneBy({ rfidCardEpc: rfidEpc });
      if (duplicateRfid) {
        throw new ConflictException(`Thẻ RFID "${rfidEpc}" đã được gán cho cán bộ khác (${duplicateRfid.managerCode})`);
      }
    }

    const hall = await this.hallRepo.findOneBy({ id: dto.lectureHallId });
    if (!hall) throw new NotFoundException(`Giảng đường ${dto.lectureHallId} không tồn tại`);

    const manager = this.managerRepo.create({
      managerCode: code,
      fullName: dto.fullName.trim(),
      lectureHallId: dto.lectureHallId,
      phone: dto.phone?.trim() || null,
      rfidCardEpc: rfidEpc,
      status: dto.status,
    });
    return this.managerRepo.save(manager);
  }

  async update(id: string, dto: UpdateManagerDto): Promise<Manager> {
    const manager = await this.findById(id);

    if (dto.managerCode) {
      const code = dto.managerCode.toUpperCase().trim();
      if (code !== manager.managerCode) {
        const duplicate = await this.managerRepo.findOneBy({ managerCode: code });
        if (duplicate) throw new ConflictException(`Mã cán bộ "${code}" đã tồn tại`);
        manager.managerCode = code;
      }
    }

    if (dto.rfidCardEpc !== undefined) {
      if (!dto.rfidCardEpc || !dto.rfidCardEpc.trim()) {
        manager.rfidCardEpc = null;
      } else {
        const epc = dto.rfidCardEpc.trim().toUpperCase();
        if (epc !== manager.rfidCardEpc) {
          const duplicateRfid = await this.managerRepo.findOneBy({ rfidCardEpc: epc });
          if (duplicateRfid && duplicateRfid.id !== manager.id) {
            throw new ConflictException(`Thẻ RFID "${epc}" đã được gán cho cán bộ khác (${duplicateRfid.managerCode})`);
          }
          manager.rfidCardEpc = epc;
        }
      }
    }

    if (dto.lectureHallId && dto.lectureHallId !== manager.lectureHallId) {
      const hall = await this.hallRepo.findOneBy({ id: dto.lectureHallId });
      if (!hall) throw new NotFoundException(`Giảng đường ${dto.lectureHallId} không tồn tại`);
      manager.lectureHallId = dto.lectureHallId;
    }

    if (dto.fullName !== undefined) manager.fullName = dto.fullName.trim();
    if (dto.phone !== undefined) manager.phone = dto.phone?.trim() || null;
    if (dto.status !== undefined) manager.status = dto.status;

    return this.managerRepo.save(manager);
  }

  async remove(id: string): Promise<void> {
    const manager = await this.findById(id);
    await this.managerRepo.delete(manager.id);
  }
}

