import { Injectable, NotFoundException, ConflictException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { SuperManager } from './super-manager.entity.js';
import { CreateSuperManagerDto } from './dto/create-super-manager.dto.js';
import { UpdateSuperManagerDto } from './dto/update-super-manager.dto.js';

@Injectable()
export class SuperManagersService {
  constructor(
    @InjectRepository(SuperManager)
    private readonly superManagerRepo: Repository<SuperManager>,
  ) {}

  async findAll(): Promise<SuperManager[]> {
    return this.superManagerRepo.find({ order: { createdAt: 'ASC' } });
  }

  async findById(id: string): Promise<SuperManager> {
    const superManager = await this.superManagerRepo.findOneBy({ id });
    if (!superManager) {
      throw new NotFoundException(`Quản lý tổng ${id} không tồn tại`);
    }
    return superManager;
  }

  async findByUsername(username: string): Promise<SuperManager> {
    const user = username.trim().toLowerCase();
    const superManager = await this.superManagerRepo.findOneBy({ username: user });
    if (!superManager) {
      throw new NotFoundException(`Quản lý tổng với username "${username}" không tồn tại`);
    }
    return superManager;
  }

  async create(dto: CreateSuperManagerDto): Promise<SuperManager> {
    const username = dto.username.trim().toLowerCase();
    const exists = await this.superManagerRepo.findOneBy({ username });
    if (exists) {
      throw new ConflictException(`Username "${dto.username}" đã tồn tại`);
    }

    const superManager = this.superManagerRepo.create({
      username,
      fullName: dto.fullName.trim(),
      password: dto.password?.trim() || null,
      phone: dto.phone?.trim() || null,
      email: dto.email?.trim().toLowerCase() || null,
      note: dto.note?.trim() || null,
    });

    return this.superManagerRepo.save(superManager);
  }

  async update(id: string, dto: UpdateSuperManagerDto): Promise<SuperManager> {
    const superManager = await this.findById(id);

    if (dto.fullName !== undefined) superManager.fullName = dto.fullName.trim();
    if (dto.password !== undefined) superManager.password = dto.password?.trim() || null;
    if (dto.phone !== undefined) superManager.phone = dto.phone?.trim() || null;
    if (dto.email !== undefined) superManager.email = dto.email?.trim().toLowerCase() || null;
    if (dto.note !== undefined) superManager.note = dto.note?.trim() || null;

    return this.superManagerRepo.save(superManager);
  }

  async remove(id: string): Promise<void> {
    const superManager = await this.findById(id);
    await this.superManagerRepo.delete(superManager.id);
  }
}

