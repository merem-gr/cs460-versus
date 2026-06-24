-- VERSUS skeleton schema
-- Run:  mysql -u root -p versus < schema.sql
--
-- The four core tables for Phase I.
-- Students will extend with: predictions, votes, achievements,
-- user_achievements, follows, comments, plus triggers and a stored procedure.

DROP DATABASE IF EXISTS versus;
CREATE DATABASE versus;
USE versus;

CREATE TABLE Users (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(50)  NOT NULL UNIQUE,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password      VARCHAR(255) NOT NULL,
    bio           TEXT,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE Brackets (
    bracket_id           INT AUTO_INCREMENT PRIMARY KEY,
    host_id              INT NOT NULL,
    title                VARCHAR(255) NOT NULL,
    description          TEXT,
    entrant_count        INT NOT NULL,
    status               ENUM(
                             'draft',
                             'predictions_open',
                             'round_1','round_2','round_3','round_4','round_5',
                             'completed'
                         ) NOT NULL DEFAULT 'predictions_open',
    created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_entrant_count CHECK (entrant_count IN (4,8,16,32)),
    CONSTRAINT fk_brackets_host  FOREIGN KEY (host_id) REFERENCES Users(user_id)
);

CREATE TABLE Entrants (
    entrant_id   INT AUTO_INCREMENT PRIMARY KEY,
    bracket_id   INT NOT NULL,
    seed         INT NOT NULL,
    name         VARCHAR(255) NOT NULL,
    CONSTRAINT fk_entrants_bracket FOREIGN KEY (bracket_id) REFERENCES Brackets(bracket_id),
    CONSTRAINT uq_entrants_seed    UNIQUE (bracket_id, seed)
);

CREATE TABLE Matchups (
    matchup_id          INT AUTO_INCREMENT PRIMARY KEY,
    bracket_id          INT NOT NULL,
    round               INT NOT NULL,
    slot                INT NOT NULL,
    entrant_a_id        INT,
    entrant_b_id        INT,
    winner_entrant_id   INT,
    votes_a             INT NOT NULL DEFAULT 0,
    votes_b             INT NOT NULL DEFAULT 0,
    CONSTRAINT fk_matchups_bracket FOREIGN KEY (bracket_id)        REFERENCES Brackets(bracket_id),
    CONSTRAINT fk_matchups_a       FOREIGN KEY (entrant_a_id)      REFERENCES Entrants(entrant_id),
    CONSTRAINT fk_matchups_b       FOREIGN KEY (entrant_b_id)      REFERENCES Entrants(entrant_id),
    CONSTRAINT fk_matchups_winner  FOREIGN KEY (winner_entrant_id) REFERENCES Entrants(entrant_id),
    CONSTRAINT uq_matchups_slot    UNIQUE (bracket_id, round, slot)
);


CREATE TABLE Predictions (
    prediction_id INTEGER  NOT NULL AUTO_INCREMENT,
    user_id       INTEGER  NOT NULL,
    matchup_id    INTEGER  NOT NULL,
    pick_id       INTEGER  NOT NULL,
    is_correct    BOOLEAN,
    points        INTEGER  NOT NULL DEFAULT 0,
    submitted_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (prediction_id),
    FOREIGN KEY (user_id)    REFERENCES Users(user_id),
    FOREIGN KEY (matchup_id) REFERENCES Matchups(matchup_id),
    FOREIGN KEY (pick_id)    REFERENCES Entrants(entrant_id),
    UNIQUE (user_id, matchup_id)
);

CREATE TABLE Votes (
    vote_id    INTEGER  NOT NULL AUTO_INCREMENT,
    user_id    INTEGER  NOT NULL,
    matchup_id INTEGER  NOT NULL,
    entrant_id INTEGER  NOT NULL,
    voted_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (vote_id),
    FOREIGN KEY (user_id)    REFERENCES Users(user_id),
    FOREIGN KEY (matchup_id) REFERENCES Matchups(matchup_id),
    FOREIGN KEY (entrant_id) REFERENCES Entrants(entrant_id),
    UNIQUE (user_id, matchup_id)
);

CREATE TABLE Achievements (
    code        VARCHAR(50)  NOT NULL,
    name        VARCHAR(100) NOT NULL,
    description TEXT         NOT NULL,
    PRIMARY KEY (code)
);

CREATE TABLE User_Achievements (
    user_id   INTEGER     NOT NULL,
    code      VARCHAR(50) NOT NULL,
    earned_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, code),
    FOREIGN KEY (user_id) REFERENCES Users(user_id),
    FOREIGN KEY (code)    REFERENCES Achievements(code)
);

CREATE TABLE Follows (
    follower_id INTEGER  NOT NULL,
    followed_id INTEGER  NOT NULL,
    followed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (follower_id, followed_id),
    FOREIGN KEY (follower_id) REFERENCES Users(user_id),
    FOREIGN KEY (followed_id) REFERENCES Users(user_id),
    CHECK (follower_id <> followed_id)
);

CREATE TABLE Comments (
    comment_id INTEGER  NOT NULL AUTO_INCREMENT,
    user_id    INTEGER  NOT NULL,
    matchup_id INTEGER  NOT NULL,
    body       TEXT     NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (comment_id),
    FOREIGN KEY (user_id)    REFERENCES Users(user_id),
    FOREIGN KEY (matchup_id) REFERENCES Matchups(matchup_id)
);

-- Seed achievements
INSERT INTO Achievements (code, name, description) VALUES
    ('bracket_maker', 'Bracket Maker', 'Host your first bracket.'),
    ('locked_in',     'Locked In',     'Submit your 10th prediction.');

-- Indexes
CREATE INDEX idx_matchups_bracket_round ON Matchups(bracket_id, round);
CREATE INDEX idx_predictions_user       ON Predictions(user_id);
CREATE INDEX idx_votes_matchup          ON Votes(matchup_id);
CREATE INDEX idx_comments_matchup       ON Comments(matchup_id);

-- Triggers
DELIMITER $$

CREATE TRIGGER trg_prediction_state
BEFORE INSERT ON Predictions
FOR EACH ROW
BEGIN
    DECLARE bstatus VARCHAR(30);
    SELECT b.status INTO bstatus
    FROM   Matchups m JOIN Brackets b ON b.bracket_id = m.bracket_id
    WHERE  m.matchup_id = NEW.matchup_id;
    IF bstatus <> 'predictions_open' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Predictions are closed for this bracket.';
    END IF;
END$$

CREATE TRIGGER trg_vote_round
BEFORE INSERT ON Votes
FOR EACH ROW
BEGIN
    DECLARE mround  INTEGER;
    DECLARE bstatus VARCHAR(30);
    SELECT m.round, b.status INTO mround, bstatus
    FROM   Matchups m JOIN Brackets b ON b.bracket_id = m.bracket_id
    WHERE  m.matchup_id = NEW.matchup_id;
    IF bstatus <> CONCAT('round_', mround) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Voting is not open for this matchup.';
    END IF;
END$$

CREATE TRIGGER trg_achievement_bracket_maker
AFTER INSERT ON Brackets
FOR EACH ROW
BEGIN
    DECLARE cnt INTEGER;
    SELECT COUNT(*) INTO cnt FROM Brackets WHERE host_id = NEW.host_id;
    IF cnt = 1 THEN
        INSERT IGNORE INTO User_Achievements (user_id, code)
        VALUES (NEW.host_id, 'bracket_maker');
    END IF;
END$$

CREATE TRIGGER trg_achievement_locked_in
AFTER INSERT ON Predictions
FOR EACH ROW
BEGIN
    DECLARE cnt INTEGER;
    SELECT COUNT(*) INTO cnt FROM Predictions WHERE user_id = NEW.user_id;
    IF cnt = 10 THEN
        INSERT IGNORE INTO User_Achievements (user_id, code)
        VALUES (NEW.user_id, 'locked_in');
    END IF;
END$$

-- Stored procedure: close a round, score predictions, advance bracket
CREATE PROCEDURE close_round(IN p_bracket_id INTEGER, IN p_round INTEGER)
BEGIN
    DECLARE done         INTEGER DEFAULT 0;
    DECLARE m_id         INTEGER;
    DECLARE a_id         INTEGER;
    DECLARE b_id         INTEGER;
    DECLARE va           INTEGER;
    DECLARE vb           INTEGER;
    DECLARE m_slot       INTEGER;
    DECLARE winner_id    INTEGER;
    DECLARE next_round   INTEGER;
    DECLARE next_slot    INTEGER;
    DECLARE total_rounds INTEGER;
    DECLARE ecount       INTEGER;

    DECLARE cur CURSOR FOR
        SELECT matchup_id, entrant_a_id, entrant_b_id, votes_a, votes_b, slot
        FROM   Matchups
        WHERE  bracket_id = p_bracket_id AND round = p_round;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;

    START TRANSACTION;

    SELECT entrant_count INTO ecount FROM Brackets WHERE bracket_id = p_bracket_id;
    SET total_rounds = FLOOR(LOG2(ecount));
    SET next_round   = p_round + 1;

    OPEN cur;
    loop1: LOOP
        FETCH cur INTO m_id, a_id, b_id, va, vb, m_slot;
        IF done THEN LEAVE loop1; END IF;

        IF vb > va THEN SET winner_id = b_id;
        ELSE             SET winner_id = a_id;
        END IF;

        UPDATE Matchups SET winner_entrant_id = winner_id WHERE matchup_id = m_id;

        UPDATE Predictions
        SET    is_correct = (pick_id = winner_id),
               points     = IF(pick_id = winner_id, 1, 0)
        WHERE  matchup_id = m_id;

        IF next_round <= total_rounds THEN
            SET next_slot = CEIL(m_slot / 2);
            IF m_slot MOD 2 = 1 THEN
                UPDATE Matchups SET entrant_a_id = winner_id
                WHERE  bracket_id = p_bracket_id AND round = next_round AND slot = next_slot;
            ELSE
                UPDATE Matchups SET entrant_b_id = winner_id
                WHERE  bracket_id = p_bracket_id AND round = next_round AND slot = next_slot;
            END IF;
        END IF;
    END LOOP;
    CLOSE cur;

    IF p_round >= total_rounds THEN
        UPDATE Brackets SET status = 'completed' WHERE bracket_id = p_bracket_id;
    ELSE
        UPDATE Brackets SET status = CONCAT('round_', next_round) WHERE bracket_id = p_bracket_id;
    END IF;

    COMMIT;
END$$

DELIMITER ;

