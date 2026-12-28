import {
  Controller,
  Get,
  Post,
  Patch,
  Put,
  Delete,
  Param,
  Body,
  Query,
} from '@nestjs/common';
import { EquipmentsService } from './equipments.service.js';
import { Equipment } from './equipment.entity.js';
import { EquipmentIncident, IncidentStatus } from './equipment-incident.entity.js';
import { CreateEquipmentDto } from './dto/create-equipment.dto.js';
import { UpdateEquipmentDto } from './dto/update-equipment.dto.js';
import { QueryEquipmentDto } from './dto/query-equipment.dto.js';

@Controller('equipments')
export class EquipmentsController {
  constructor(private readonly equipmentsService: EquipmentsService) {}

  /**
   * Danh sách thiết bị: tìm kiếm theo tên, epc, loại; lọc theo trạng thái
   */
  @Get()
  findAll(@Query() query: QueryEquipmentDto): Promise<Equipment[]> {
    return this.equipmentsService.findAll(query);
  }

  /** Lookup by EPC — được gọi ngay sau mỗi lần RFID Single Scan */
  @Get('epc/:epc')
  findByEpc(@Param('epc') epc: string): Promise<Equipment> {
    return this.equipmentsService.findByEpc(epc);
  }

  /** Lắng nghe quét 1 thẻ từ phần cứng PN532 I2C (trên Jetson Nano) */
  @Get('scan/hardware')
  scanHardware(): Promise<{ success: boolean; epc?: string; message: string }> {
    return this.equipmentsService.scanRfidHardware();
  }

  /** Toàn bộ lịch sử sự cố thiết bị (phải khai báo TRƯỚC @Get(':id')) */
  @Get('incidents')
  findAllIncidents(@Query('status') status?: IncidentStatus): Promise<EquipmentIncident[]> {
    return this.equipmentsService.findAllIncidents(status);
  }

  /** Lịch sử sự cố của một thiết bị cụ thể */
  @Get(':id/incidents')
  findEquipmentIncidents(@Param('id') id: string): Promise<EquipmentIncident[]> {
    return this.equipmentsService.findIncidentsByEquipment(id);
  }

  @Get(':id')
  findOne(@Param('id') id: string): Promise<Equipment> {
    return this.equipmentsService.findById(id);
  }

  @Post()
  create(@Body() dto: CreateEquipmentDto): Promise<Equipment> {
    return this.equipmentsService.create(dto);
  }

  @Patch(':id')
  update(
    @Param('id') id: string,
    @Body() dto: UpdateEquipmentDto,
  ): Promise<Equipment> {
    return this.equipmentsService.update(id, dto);
  }

  @Put(':id')
  fullUpdate(
    @Param('id') id: string,
    @Body() dto: UpdateEquipmentDto,
  ): Promise<Equipment> {
    return this.equipmentsService.update(id, dto);
  }

  @Delete(':id')
  async remove(@Param('id') id: string): Promise<{ success: boolean; message: string }> {
    await this.equipmentsService.remove(id);
    return { success: true, message: `Thiet bi ${id} da duoc xoa thanh cong` };
  }
}

