import { IsString, IsNotEmpty, IsOptional, MaxLength } from 'class-validator';

export class CreateLectureHallDto {
  @IsString()
  @IsNotEmpty()
  @MaxLength(20)
  code: string; // 'GDA', 'GDB'

  @IsString()
  @IsNotEmpty()
  @MaxLength(100)
  name: string; // 'Giảng đường A'

  @IsOptional()
  @IsString()
  @MaxLength(255)
  location?: string;
}

