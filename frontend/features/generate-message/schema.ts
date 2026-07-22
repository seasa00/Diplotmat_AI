import { z } from "zod";
import { channels, languages, recipients, scenarios, tones } from "@/lib/generate-api";

export const generateSchema = z.object({
  received_message: z.string().trim().max(5000, "Received message must be 5,000 characters or fewer."),
  raw_response: z.string().trim().min(1, "Enter what you want to say.").max(5000, "Response must be 5,000 characters or fewer."),
  scenario: z.enum(scenarios),
  must_include: z.string().max(5000, "Required points are too long."),
  must_not_say: z.string().max(5000, "Forbidden statements are too long."),
  channel: z.enum(channels),
  tone: z.enum(tones),
  goal: z.string().trim().min(1, "Describe what you want the message to achieve.").max(500, "Goal must be 500 characters or fewer."),
  recipient: z.enum(recipients),
  language: z.enum(languages),
});

export type GenerateFormValues = z.infer<typeof generateSchema>;
