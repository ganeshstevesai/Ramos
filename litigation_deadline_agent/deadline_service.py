# litigation_deadline_agent/deadline_service.py

from sqlalchemy.orm import Session
from datetime import datetime
import logging

from db import LitigationCase, Deadline
from .rules_engine import RulesEngine

# =========================
# LOGGING CONFIG
# =========================

logging.basicConfig(level=logging.INFO)


class DeadlineService:

    @staticmethod
    async def create_case_with_deadlines(
        db: Session,
        case_data
    ):
        """
        Create litigation case,
        calculate deadlines,
        and store everything in SQLite.
        """

        try:

            logging.info("Starting case creation workflow...")

            # =========================
            # CREATE CASE
            # =========================

            case = LitigationCase(
                case_name=case_data.case_name.strip(),
                court=case_data.court.strip(),
                attorney_name=case_data.attorney_name.strip(),
                trigger_event=case_data.trigger_event.strip(),
                trigger_date=case_data.trigger_date,
                user_email=case_data.user_email.strip()
            )

            db.add(case)
            db.commit()
            db.refresh(case)

            logging.info(f"Case saved successfully | ID: {case.id}")

            # =========================
            # CALCULATE DEADLINES
            # =========================

            deadlines_data = RulesEngine.calculate_all_deadlines(
                db=db,
                case_name=case.case_name,
                court=case.court,
                trigger_event=case.trigger_event,
                trigger_date=case.trigger_date
            )

            logging.info(f"Calculated deadlines: {deadlines_data}")

            # =========================
            # VALIDATION
            # =========================

            if not deadlines_data:

                logging.warning(
                    "No deadlines returned from RulesEngine"
                )

                return case

            # =========================
            # SAVE DEADLINES
            # =========================

            saved_count = 0

            for d in deadlines_data:

                try:

                    logging.info(
                        f"Saving deadline: {d}"
                    )

                    deadline = Deadline(
                        case_id=case.id,
                        deadline_type=d.get("deadline_type"),
                        due_date=d.get("due_date"),
                        description=d.get(
                            "description",
                            "No description"
                        ),
                        reminder_sent=False
                    )

                    db.add(deadline)

                    saved_count += 1

                except Exception as deadline_error:

                    logging.error(
                        f"Failed to save deadline: {deadline_error}"
                    )

            # =========================
            # COMMIT DEADLINES
            # =========================

            db.commit()

            logging.info(
                f"{saved_count} deadlines saved successfully"
            )

            # =========================
            # VERIFY SAVED DATA
            # =========================

            stored_deadlines = db.query(Deadline).filter(
                Deadline.case_id == case.id
            ).all()

            logging.info(
                f"Verified stored deadlines count: "
                f"{len(stored_deadlines)}"
            )

            return case

        except Exception as e:

            logging.error(
                f"Deadline workflow failed: {str(e)}"
            )

            db.rollback()

            raise e