import { Injectable, NotFoundException, ConflictException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { LectureHall } from './lecture-hall.entity.js';
import { CreateLectureHallDto } from './dto/create-lecture-hall.dto.js';
import { UpdateLectureHallDto } from './dto/update-lecture-hall.dto.js';

@Injectable()
export class LectureHallsService {
  constructor(
    @InjectRepository(LectureHall)
    private readonly hallRepo: Repository<LectureHall>,
  ) {}

  async findAll(): Promise<LectureHall[]> {
    return this.hallRepo.find({
      relations: { managers: true, equipments: true },
      order: { code: 'ASC' },
    });
  }

  async findById(id: string): Promise<LectureHall> {
    const hall = await this.hallRepo.findOne({
      where: { id },
      relations: { managers: true, equipments: true },
    });
    if (!hall) throw new NotFoundException(`Giảng đường với ID ${id} không tồn tại`);
    return hall;
  }

  async findByCode(code: string): Promise<LectureHall> {
    const hall = await this.hallRepo.findOne({
      where: { code: code.toUpperCase().trim() },
      relations: { managers: true, equipments: true },
    });
    if (!hall) throw new NotFoundException(`Giảng đường "${code}" không tồn tại`);
    return hall;
  }

  async create(dto: CreateLectureHallDto): Promise<LectureHall> {
    const code = dto.code.toUpperCase().trim();
    const exists = await this.hallRepo.findOneBy({ code });
    if (exists) {
      throw new ConflictException(`Mã giảng đường "${code}" đã tồn tại`);
    }

    const hall = this.hallRepo.create({
      code,
      name: dto.name.trim(),
      location: dto.location?.trim() || null,
    });
    return this.hallRepo.save(hall);
  }

  async update(id: string, dto: UpdateLectureHallDto): Promise<LectureHall> {
    const hall = await this.findById(id);

    if (dto.code) {
      const code = dto.code.toUpperCase().trim();
      if (code !== hall.code) {
        const duplicate = await this.hallRepo.findOneBy({ code });
        if (duplicate) throw new ConflictException(`Mã giảng đường "${code}" đã tồn tại`);
        hall.code = code;
      }
    }

    if (dto.name !== undefined) hall.name = dto.name.trim();
    if (dto.location !== undefined) hall.location = dto.location?.trim() || null;

    return this.hallRepo.save(hall);
  }

  async remove(id: string): Promise<void> {
    const hall = await this.findById(id);
    await this.hallRepo.delete(hall.id);
  }
}

