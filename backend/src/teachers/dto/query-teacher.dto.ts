import { IsOptional, IsString, IsEnum } from 'class-validator';
import { TeacherRole, TeacherStatus } from '../teacher.entity.js';

export class QueryTeacherDto {
  @IsOptional()
  @IsString()
  search?: string;

  @IsOptional()
  @IsString()
  status?: TeacherStatus | 'all';

  @IsOptional()
  @IsEnum(TeacherRole)
  role?: TeacherRole;
}
