import { z } from "zod";

// The Content-Security-Policy forbids code generation, which zod would otherwise try.
z.config({ jitless: true });

export { z };
