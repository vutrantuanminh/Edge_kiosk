import { Controller, Get, Post, Patch, Delete, Param, Body } from '@nestjs/common';
import { ManagersService } from './managers.service.js';
import { Manager } from './manager.entity.js';
import { CreateManagerDto } from './dto/create-manager.dto.js';
import { UpdateManagerDto } from './dto/update-manager.dto.js';

@Controller('managers')
export class ManagersController {
  constructor(private readonly managersService: ManagersService) {}

  @Get()
  findAll(): Promise<Manager[]> {
    return this.managersService.findAll();
  }

  @Get('code/:code')
  findByCode(@Param('code') code: string): Promise<Manager> {
    return this.managersService.findByCode(code);
  }

  @Get('rfid/:epc')
  findByRfid(@Param('epc') epc: string): Promise<Manager> {
    return this.managersService.findByRfid(epc);
  }

  @Get(':id')
  findOne(@Param('id') id: string): Promise<Manager> {
    return this.managersService.findById(id);
  }

  @Post()
  create(@Body() dto: CreateManagerDto): Promise<Manager> {
    return this.managersService.create(dto);
  }

  @Patch(':id')
  update(@Param('id') id: string, @Body() dto: UpdateManagerDto): Promise<Manager> {
    return this.managersService.update(id, dto);
  }

  @Delete(':id')
  async remove(@Param('id') id: string): Promise<{ success: boolean; message: string }> {
    await this.managersService.remove(id);
    return { success: true, message: `Cán bộ quản lý ${id} đã được xóa` };
  }
}

