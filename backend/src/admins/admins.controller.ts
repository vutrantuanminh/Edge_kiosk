import { Controller, Get, Post, Patch, Delete, Param, Body } from '@nestjs/common';
import { AdminsService } from './admins.service.js';
import { Admin } from './admin.entity.js';
import { CreateAdminDto } from './dto/create-admin.dto.js';
import { UpdateAdminDto } from './dto/update-admin.dto.js';

@Controller('admins')
export class AdminsController {
  constructor(private readonly adminsService: AdminsService) {}

  @Get()
  findAll(): Promise<Admin[]> {
    return this.adminsService.findAll();
  }

  @Get(':id')
  findOne(@Param('id') id: string): Promise<Admin> {
    return this.adminsService.findById(id);
  }

  @Post()
  create(@Body() dto: CreateAdminDto): Promise<Admin> {
    return this.adminsService.create(dto);
  }

  @Patch(':id')
  update(@Param('id') id: string, @Body() dto: UpdateAdminDto): Promise<Admin> {
    return this.adminsService.update(id, dto);
  }

  @Delete(':id')
  async remove(@Param('id') id: string): Promise<{ success: boolean; message: string }> {
    await this.adminsService.remove(id);
    return { success: true, message: `Admin ${id} deleted` };
  }
}

