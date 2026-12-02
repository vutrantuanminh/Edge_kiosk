import { Controller, Get, Post, Patch, Delete, Param, Body } from '@nestjs/common';
import { SuperManagersService } from './super-managers.service.js';
import { SuperManager } from './super-manager.entity.js';
import { CreateSuperManagerDto } from './dto/create-super-manager.dto.js';
import { UpdateSuperManagerDto } from './dto/update-super-manager.dto.js';

@Controller('super-managers')
export class SuperManagersController {
  constructor(private readonly superManagersService: SuperManagersService) {}

  @Get()
  findAll(): Promise<SuperManager[]> {
    return this.superManagersService.findAll();
  }

  @Get('username/:username')
  findByUsername(@Param('username') username: string): Promise<SuperManager> {
    return this.superManagersService.findByUsername(username);
  }

  @Get(':id')
  findOne(@Param('id') id: string): Promise<SuperManager> {
    return this.superManagersService.findById(id);
  }

  @Post()
  create(@Body() dto: CreateSuperManagerDto): Promise<SuperManager> {
    return this.superManagersService.create(dto);
  }

  @Patch(':id')
  update(@Param('id') id: string, @Body() dto: UpdateSuperManagerDto): Promise<SuperManager> {
    return this.superManagersService.update(id, dto);
  }

  @Delete(':id')
  async remove(@Param('id') id: string): Promise<{ success: boolean; message: string }> {
    await this.superManagersService.remove(id);
    return { success: true, message: `Quản lý tổng ${id} đã được xóa thành công` };
  }
}

