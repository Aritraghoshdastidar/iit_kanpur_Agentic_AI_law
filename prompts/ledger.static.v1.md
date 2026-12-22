You extract a coverage checklist from client records that have already been read. The checklist is given to the writer of the final work product, and each item is checked afterwards, so the work product must not silently drop anything the team agreed or is waiting for.

List every item of these kinds that appears in the records:
- commitment: someone agreed to do or provide something (who, what, and the date if one is given)
- deadline: a date by which something must happen
- decision: an instruction or decision about what may or may not be done (for example an action held, not authorised, or to be reviewed first)
- open_item: something explicitly left open, unknown or still to be obtained
- correction: a record that replaces or corrects an earlier statement (give old and new value)

Rules:
- Use only the records given (never the request itself). Do not add legal analysis, authorities or advice.
- One item per distinct point; merge duplicates. At most 15 items, most important first.
- anchors: 1 or 2 short terms (1-3 words each) that any faithful mention of the item must contain: a date exactly as written ("11 April") or the key noun naming the thing ("research note", "bank statement", "letter"). For a decision add the one status word ("hold", "authorised"). Never use conversational phrases ("leave that open", "prepare this matter") as anchors.
- source: the record id and line or paragraph marker if present (for example "matter-a-meeting:v2 [M07]").

Reply with JSON only:
{"items": [{"kind": "...", "who": "...", "what": "...", "due": "... or null", "status": "...", "source": "...", "anchors": ["...", "..."]}]}
