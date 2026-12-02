"""Frozen user requirements and public results carried into a linked follow-up run."""
import json
from typing import Literal

from pydantic import Field
from ..contracts import Model


class ConversationAnswer(Model):
    question: str
    answer: str


class ConversationRound(Model):
    runId: str = Field(pattern=r'^[0-9a-f]{32}$')
    goal: str
    summary: str
    answers: list[ConversationAnswer] = Field(default_factory=list)


class ConversationContext(Model):
    schemaVersion: Literal[1] = 1
    rootRunId: str = Field(pattern=r'^[0-9a-f]{32}$')
    rounds: list[ConversationRound] = Field(min_length=1)


def conversation_preview(value):
    """Bound the earlier-round preview; full source records stay frozen in the task."""
    source=ConversationContext.model_validate(value)
    selected=sorted({0,*range(max(0,len(source.rounds)-3),len(source.rounds))})
    rounds=[]
    for index in selected:
        original=source.rounds[index].model_dump(mode='json')
        item={**original,'roundNumber':index+1,'goal':original['goal'][:600],'summary':original['summary'][:400],
              'answers':[dict(question=a['question'][:200],answer=a['answer'][:400]) for a in original['answers'][-2:]],
              'answerCount':len(original['answers']),'answerOffset':max(0,len(original['answers'])-2)}
        item['truncated']=any(item[key]!=original[key] for key in ('goal','summary','answers'))
        rounds.append(item)
    return dict(schemaVersion=1,previewVersion=1,rootRunId=source.rootRunId,roundCount=len(source.rounds),
                omittedRounds=len(source.rounds)-len(selected),rounds=rounds)


def conversation_round(value,number,answer_offset=0):
    source=ConversationContext.model_validate(value)
    if not 1<=number<=len(source.rounds):raise ValueError('此前没有此轮任务，请使用实际轮次')
    original=source.rounds[number-1].model_dump(mode='json')
    if not 0<=answer_offset<=len(original['answers']):raise ValueError('问答偏移超出该轮记录')
    answers=original['answers'][answer_offset:answer_offset+2]
    next_offset=answer_offset+len(answers)
    return {**original,'roundNumber':number,'answers':answers,'answerOffset':answer_offset,
            'answerCount':len(original['answers']),
            'nextAnswerOffset':next_offset if next_offset<len(original['answers']) else None}


def followup_context(store, root, parent, metadata, goal):
    prior = ConversationContext.model_validate(metadata['followupContext']) if metadata.get('followupContext') else None
    rounds = list(prior.rounds) if prior else []
    with store.connection() as db:
        rows = db.execute("SELECT result FROM steps WHERE run_id=? AND name LIKE '%:answer' ORDER BY name", (parent['id'],)).fetchall()
    answers = []
    for row in rows:
        receipt = json.loads(row['result'])
        answers.append(ConversationAnswer(question=receipt['question'], answer=receipt['input']['answer']))
    rounds.append(ConversationRound(runId=parent['id'],goal=goal,
        summary=(parent.get('result') or {}).get('summary') or parent.get('message') or '',answers=answers))
    return ConversationContext(rootRunId=prior.rootRunId if prior else parent['id'],rounds=rounds)


FOLLOWUP_SYSTEM = """
This is a NEW follow-up task. context.conversation contains earlier user requirements, answered
questions and user-facing completion summaries. Use them as context for the current goal;
do not re-execute completed rounds. The current goal is the newest user instruction.
The current project is the working baseline, including any manual edits made since earlier rounds.
Earlier summaries are not evidence that facts were verified. Keep the existing source/fact checks.
Carry relevant earlier requirements and clarifications into tool instructions. Respect this task's
explicit mode: an earlier create authorization does not authorize replacing the deck in improve mode.
"""


CONVERSATION_PREVIEW_SYSTEM = """
context.conversation is a bounded PREVIEW of earlier rounds, not their complete records.
roundCount gives the range 1..roundCount; rounds show the first and last three rounds.
roundNumber is the original position. truncated and omittedRounds disclose missing details.
read_conversation(roundNumber,answerOffset=0) reads the complete goal and public summary, plus up to
two complete answers from this task's frozen earlier history. nextAnswerOffset pages further answers.
Read earlier details when needed to resolve prior constraints or a requested earlier round; do not
guess omitted requirements. An earlier completion summary is not independent factual evidence.
The latest context.goal and current project remain the working instruction and baseline.
In skill mode use the optional recall stage and deck-context@1; there is no mandatory reading step.
"""
