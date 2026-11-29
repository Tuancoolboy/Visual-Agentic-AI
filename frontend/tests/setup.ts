import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';
afterEach(() => {cleanup(); vi.restoreAllMocks();});
Object.defineProperty(URL, 'createObjectURL', {value: vi.fn(()=>'blob:preview'),writable:true});
Object.defineProperty(URL, 'revokeObjectURL', {value: vi.fn(),writable:true});
