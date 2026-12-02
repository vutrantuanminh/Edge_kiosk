import { Injectable, NotFoundException, ConflictException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Admin } from './admin.entity.js';
import { CreateAdminDto } from './dto/create-admin.dto.js';
import { UpdateAdminDto } from './dto/update-admin.dto.js';

@Injectable()
export class AdminsService {
  constructor(
    @InjectRepository(Admin)
    private readonly adminRepo: Repository<Admin>,
  ) {}

  async findAll(): Promise<Admin[]> {
    return this.adminRepo.find({ order: { createdAt: 'ASC' } });
  }

  async findById(id: string): Promise<Admin> {
    const admin = await this.adminRepo.findOneBy({ id });
    if (!admin) throw new NotFoundException(`Admin ${id} not found`);
    return admin;
  }

  async findByUsername(username: string): Promise<Admin> {
    const admin = await this.adminRepo.findOneBy({ username });
    if (!admin) throw new NotFoundException(`Admin with username "${username}" not found`);
    return admin;
  }

  async create(dto: CreateAdminDto): Promise<Admin> {
    const exists = await this.adminRepo.findOneBy({ username: dto.username.trim() });
    if (exists) {
      throw new ConflictException(`Admin username "${dto.username}" already exists`);
    }

    const admin = this.adminRepo.create({
      username: dto.username.trim(),
      fullName: dto.fullName.trim(),
      note: dto.note?.trim() || null,
    });
    return this.adminRepo.save(admin);
  }

  async update(id: string, dto: UpdateAdminDto): Promise<Admin> {
    const admin = await this.findById(id);

    if (dto.fullName !== undefined) admin.fullName = dto.fullName.trim();
    if (dto.note !== undefined) admin.note = dto.note?.trim() || null;

    return this.adminRepo.save(admin);
  }

  async remove(id: string): Promise<void> {
    const admin = await this.findById(id);
    await this.adminRepo.delete(admin.id);
  }
}

