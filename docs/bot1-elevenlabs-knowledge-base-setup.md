# Bot 1 ElevenLabs Knowledge Base Setup

## Purpose

Use `Bot1_Production_Knowledge_Base_V1.docx` as supporting knowledge for short FAQ and objection handling. The Bot 1 controller remains the source of truth for state, field capture, question order, callback handling, and closeout.

## Manual Setup

1. Open the approved Bot 1 agent in ElevenLabs.
2. Upload `Bot1_Production_Knowledge_Base_V1.docx` under the agent knowledge base.
3. Keep the existing `bot1_next_question` tool connected.
4. Keep the agent prompt rule that every user turn calls the tool and speaks `spoken_reply` exactly once.
5. Do not paste the full DOCX into the system prompt.
6. Do not let the knowledge base generate a second answer after a controller FAQ response.
7. Do not change the live voice ID during backend deployment.

## Supported Interruptions

The controller now answers these interruptions briefly and resumes the same approved question:

- Why did you call?
- Where are you calling from?
- Which company is this?
- What services do you provide?
- Can you send details on WhatsApp?
- What is the pricing?

Busy, not-interested, and do-not-contact responses follow their existing disposition paths instead of resuming qualification.

## Voice QA

For the next QA call, manually test a professional Indian female voice with:

- Clear Hindi, English, and Hinglish pronunciation.
- Medium pace and stable phone-audio delivery.
- No exaggerated emotion or sales tone.

Record the selected ElevenLabs voice ID only in private runtime configuration after approval. Do not commit it to the repository.

## Validation

- Ask each supported interruption at the opening and mid-flow.
- Confirm the answer is one or two short sentences.
- Confirm the same qualification state resumes.
- Confirm no pricing quote, guarantee, negotiation, or long pitch is added.
- Confirm busy asks for a callback time.
- Confirm not interested closes politely.
- Confirm DNC closes and sets `do_not_contact=true`.
