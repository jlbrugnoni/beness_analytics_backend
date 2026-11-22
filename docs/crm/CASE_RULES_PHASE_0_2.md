# Phase 0.2 — follow-up case rules

Status: all six decisions and overall Phase0.2 accepted by the owner.
No application/data changes or implementation authorization in this subphase.
Record the accepted specification in its feature-branch step commit.

## Decision 1 — case boundary and reason (accepted)

Owner agreed: one active case per client/site and one primary opening reason.

- Each active case has one responsible studio and one assigned employee or is unassigned.
- Another reason to contact the same client does not create a parallel active case.
  Staff add context/an activity to the existing case and can see current client facts.
- The primary reason is an opening snapshot retained for history. A substantial new
  episode may require closing the old case and opening another with a new reason.
- An authorized manager can transfer responsibility between studios within the site.
  Visibility and eligible-assignee checks are separate rules, not implicit grants.
- Closed cases do not prevent a new episode. Duplicate simultaneous creation must
  be prevented at the database/service level, not just by hiding a UI button.
- Awaiting purchase confirmation remains active under Decision5. Restricting outreach
  under Decision6 does not close a case; it remains subject to the same one-active-
  case boundary until an authorized user explicitly closes it.

## Decision 2 — purchases at another studio (accepted)

Owner agreed that a qualifying purchase at another studio within the same site can
satisfy the case's objective. A qualifying membership can satisfy renewal follow-up;
a qualifying non-trial purchase can satisfy trial-conversion follow-up. Unrelated
purchases do not automatically resolve the case. Closure remains a manual decision,
supported by the system's evidence/suggestion.

A separate capability will permit cross-studio resolution CONFIRMATION without
granting access to the other studio's transaction details or monetary amounts.
Permitted message: “A qualifying purchase has been recorded. Review closing this
case.” Detailed evidence still requires the relevant studio/data/money permissions.
Without the confirmation capability, flag the case for an authorized manager's
review without exposing the restricted transaction. Role defaults and exact access
rules are to be specified in Phase0.3/1; no grants change in this discussion.

This applies to the existing client identity within one site. It does not authorize
cross-site identity matching by name, expanded studio access or automatic closure.

## Decision 3 — contact scheduling (accepted)

Owner accepted the following rules:

- Contact date is required; time is optional. Date-only scheduling is supported.
- One planned activity per open case.
- Board grouping uses the responsible studio's local date: earlier dates are
  Overdue, the current date is Today, and later dates are Upcoming. An optional
  contact time helps order today's work; passing that time does not move the card
  out of Today into the previous-day Overdue group.
- Rescheduling an unattempted contact updates that same planned activity and adds
  an audit entry. It does not create a completed contact attempt.
- Recording an actual attempt completes the activity, including No answer. The
  next planned contact is a new activity, preserving the previous attempt.
- Unscheduled contacts may be recorded directly as completed activities.
- Saving a contact requires an explicit next step: schedule another activity,
  await purchase confirmation, or close the case. Active work cannot silently lose
  its next action. Purchase-confirmation and closure details follow in Decisions4–5.

## Decision 4 — closure and reopening (accepted)

Owner accepted separate close and reopen permissions. Frontdesk may close eligible
cases they manage when permitted; reopening is normally a manager capability.
Role presets and exact eligibility will be specified in Phase0.3.

Closure outcomes:
- Purchased / renewed: the case objective was achieved.
- Follow-up completed: further contact is unnecessary for another reason.
- Not interested: the client declined this follow-up.
- Unable to contact: staff decided to stop further attempts.
- Created by mistake: incorrect or duplicate follow-up.

A short explanation is required, except when Purchased / renewed is supported by
a qualifying imported purchase. A purchase reported only in Mindbody uses Awaiting
purchase confirmation first. Closure cancels any remaining planned activity, removes
the case from the active board, and preserves all history plus closing actor/time.

Reopening requires its permission, a reason and a new contact date. Reopen the same
case/history only if there is no other active case for the client/site. A genuinely
new follow-up episode (e.g. another lapse months later) creates a new case instead.

Not interested closes the current episode; it does not set a durable do-not-contact
restriction. Explicit requests to stop future outreach follow Decision6.

## Decision 5 — awaiting purchase confirmation (accepted)

Owner accepted this workflow, including a mandatory internal review date:

1. Staff checks Mindbody and selects Already bought — awaiting confirmation.
2. Record a short note describing the purchase and its date if known.
3. Move the case to the awaiting-confirmation column and cancel planned outreach,
   preserving its history. This state remains active for the one-case/client/site rule.
4. Set an internal review date, distinct from a client contact activity. Reaching
   this date highlights review work; it does not create an attempt or resume outreach.

After imports, a qualifying purchase produces confirmation and a manual closure
suggestion, subject to cross-studio confirmation permissions. Absence from one
upload is not proof of no purchase and does not automatically move the case back.

At review, an authorized employee may retain awaiting-confirmation with a new review
date, close under Decision4, or resume follow-up with an explanation and a new contact
date. No automatic case closure, new parallel case or contact attempt is implied.

## Decision 6 — do-not-contact behavior (accepted)

Owner accepted a persistent restriction on the client WITHIN THE SITE, independent
of any one case and effective across that site's studios.

- Staff authorized to record contacts can set it when the client explicitly requests
  no further outreach. Require an explanation and record the actor/time automatically.
- Block new follow-up cases, planned outbound outreach and contact shortcuts.
- Existing cases stay visible with a prominent restriction. Cancel planned contacts
  without deleting their history and flag the case for manager review. This neither
  implies a purchase/renewal nor automatically closes the case.
- A manager can close the case with the additional outcome Do not contact.
- Removal requires a separate Remove do-not-contact restriction permission and an
  explanation. Removal never automatically reopens a case or schedules outreach.
- Staff may still record incoming communication or the opt-out itself. The
  restriction prevents outbound follow-up, not accurate interaction history.
- Users who may legitimately view the client see the restriction without acquiring
  another studio's private notes or other restricted information.
- Not interested closes an episode only; it does not set this persistent restriction.

## Consolidated lifecycle requirements

| Situation | Active-case boundary | Planned outbound contact | Required next action |
| --- | --- | --- | --- |
| Ordinary open case | Active | At most one; date required, time optional | Scheduled contact |
| Awaiting purchase confirmation | Active | None; existing plan cancelled | Internal review date |
| Do-not-contact restriction on an existing case | Still active until explicit closure | None; outbound actions blocked | Manager review |
| Closed case | Not active | None; remaining plan cancelled | History only |

This table reconciles the individually agreed rules, not additional workflow
approval. Inbound/completed interactions and audit entries are not planned outbound
activities. Internal review dates must not inflate attempted-contact statistics.

The UI placement of restricted manager-review cases and role/capability defaults
will be designed in Phase0.3. No additional Kanban column or hidden work queue is
implicitly approved here; restricted work must remain discoverable by managers.
Closing for Do not contact leaves the site-wide restriction intact. Removing it
leaves closed cases closed and does not recreate cancelled planned contacts.

## Acceptance checkpoint

All six decisions were accepted individually, then the owner accepted the consolidated
Phase0.2 specification with “yes”. No application code, models, permissions,
existing user grants or data have changed in this phase. Record this accepted
specification on feature/client-follow-up. Next, present Phase0.3's detailed scope
and await explicit approval before starting it.
No push, merge to main, deployment or production write is included.
