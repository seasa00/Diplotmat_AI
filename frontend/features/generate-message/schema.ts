import { z } from "zod";
import { channels, languages, recipients, tones } from "@/lib/generate-api";

export const generateSchema = z.object({
  message: z.string().trim().min(1, "Enter the message you want to rewrite.").max(5000, "Message must be 5,000 characters or fewer."),
  channel: z.enum(channels),
  tone: z.enum(tones),
  goal: z.string().trim().min(1, "Describe what you want the message to achieve.").max(500, "Goal must be 500 characters or fewer."),
  recipient: z.enum(recipients),
  language: z.enum(languages),
});

export type GenerateFormValues = z.infer<typeof generateSchema>;
